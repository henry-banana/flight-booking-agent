import json
import sys
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, Any, Literal, NoReturn
from uuid import uuid4

import questionary
import typer
from pydantic import SecretStr, ValidationError
from rich.console import Console

from flight_agent.application.composition import VARIANTS, open_run
from flight_agent.application.intake import (
    AIRLINES,
    AIRPORTS,
    build_live_catalog,
    extract_request,
    is_empty_draft,
    parse_vnd,
)
from flight_agent.configuration.loader import (
    ConfigSources,
    ConfigurationError,
    config_path,
    load_profiles,
    resolve_config,
)
from flight_agent.configuration.models import (
    BoundKey,
    Connection,
    CredentialReference,
    FakeConfig,
    LLMConfig,
    Profile,
    UserSettings,
)
from flight_agent.configuration.storage import (
    load_settings,
    reset_profile,
    save_profile,
    save_settings,
    set_default_profile,
    write_json,
)
from flight_agent.domain.contracts import Handoff
from flight_agent.domain.models import PermissionPolicy, RequestDraft
from flight_agent.environment.scenarios import ScenarioInputs, load_scenario
from flight_agent.evaluation.live_gate import require_live_profile, require_pilot
from flight_agent.evaluation.manifest import PROFILES, RunKey, build_manifest
from flight_agent.evaluation.runner import BenchmarkRunner, response_for
from flight_agent.harness.trace import TraceEvent
from flight_agent.llm.compatibility import check_compatibility
from flight_agent.llm.contracts import ModelError

from .shell import SlashSession
from .transcript import (
    BookingTranscript,
    LiveKeyWatcher,
    render_approval,
    render_flights_catalog,
    render_request_confirmation,
    render_result,
    render_trace_details,
)

app = typer.Typer(
    no_args_is_help=False,
    help="Flight Booking Agent: interactive Pi-style CLI and one-shot runner.",
)
config_app = typer.Typer(no_args_is_help=True)
models_app = typer.Typer(no_args_is_help=True)
app.add_typer(config_app, name="config")
app.add_typer(models_app, name="models")
console = Console()


def output(data: object) -> None:
    typer.echo(json.dumps(data, ensure_ascii=False, indent=2, default=str))


def fail(message: str, code: int = 2) -> NoReturn:
    typer.echo(message, err=True)
    raise typer.Exit(code)


def _interactive() -> bool:
    return sys.stdin.isatty()


def _prompt(name: str, default: str = "") -> str:
    value = questionary.text(name, default=default).unsafe_ask()
    if value is None:
        raise KeyboardInterrupt
    return str(value)


def _setup(name: str, editing: bool = False) -> LLMConfig | None:
    if not _interactive():
        fail(
            "Setup needs a terminal. Edit config.json and select a private credential source for automation."
        )
    directory = config_path()
    previous = load_profiles(directory).profiles.get(name) if editing else None
    provider = _prompt("Provider label", previous.provider_id if previous else "")
    endpoint = _prompt("API base URL", previous.base_url if previous else "https://")
    model = _prompt("Model ID", previous.model if previous else "")
    allow_http = bool(
        endpoint.startswith("http://")
        and questionary.confirm(
            "Allow cleartext HTTP for this loopback endpoint?", default=False
        ).unsafe_ask()
    )
    binding = Connection(
        provider_id=provider, base_url=endpoint, allow_loopback_http=allow_http
    )
    selected_schema: Literal["prompt", "native"] = "prompt"
    if editing:
        chosen_schema = questionary.select(
            "Structured plan output",
            choices=["prompt", "native"],
            default=previous.schema_mode if previous else "prompt",
        ).unsafe_ask()
        if chosen_schema not in {"prompt", "native"}:
            raise KeyboardInterrupt
        selected_schema = "native" if chosen_schema == "native" else "prompt"
    source = questionary.select(
        "Credential source",
        choices=["environment variable", "session-only key", "save key locally"],
    ).unsafe_ask()
    key = None
    reference: CredentialReference | None
    if source == "environment variable":
        reference = CredentialReference(
            source="env", name=_prompt("Environment variable name"), binding=binding
        )
    elif source in {"session-only key", "save key locally"}:
        entered = questionary.password("API key").unsafe_ask()
        if entered is None:
            raise KeyboardInterrupt
        key = BoundKey(binding=binding, key=SecretStr(entered))
        reference = (
            CredentialReference(
                source="stored", credential_id=uuid4().hex, binding=binding
            )
            if source == "save key locally"
            else None
        )
    else:
        raise KeyboardInterrupt
    profile = Profile(
        **binding.model_dump(),
        model=model,
        credential=reference,
        schema_mode=selected_schema,
    )
    resolved = resolve_config(
        ConfigSources(
            directory=directory, profile=profile, profile_name=name, session=key
        )
    )
    assert isinstance(resolved, LLMConfig)
    if questionary.confirm(
        "Run the compatibility check now?", default=False
    ).unsafe_ask():
        _test_connection(resolved)
    if (
        reference is not None
        and questionary.confirm("Save this profile?", default=True).unsafe_ask()
    ):
        save_profile(directory, name, profile, key)
        typer.echo(f"Saved profile {name}.")
    elif reference is None:
        typer.echo("The key is available in this interactive session only.")
    return resolved


def _configured(profile: str | None, offline: bool):
    return resolve_config(ConfigSources(profile_name=profile, offline=offline))


def _apply_model_override(
    selected: LLMConfig | FakeConfig, model: str | None
) -> LLMConfig | FakeConfig:
    if model is None:
        return selected
    if not isinstance(selected, LLMConfig):
        fail("Cannot combine --model with --offline.")
    model_id = model.strip()
    if not model_id:
        fail("Model ID cannot be empty.")
    return selected.model_copy(
        update={"profile": selected.profile.model_copy(update={"model": model_id})}
    )


def _list_models(selected: LLMConfig) -> list[str]:
    if selected.profile.allowed_models:
        return list(selected.profile.allowed_models)
    from flight_agent.llm.native import OpenAICompatibleModel

    model = OpenAICompatibleModel(selected, lambda: None)
    try:
        return [
            item.id
            for item in model.client.models.list(
                timeout=selected.profile.timeout_seconds
            ).data
        ]
    finally:
        if hasattr(model, "close"):
            model.close()


def _list_models_safe(selected: LLMConfig) -> list[str]:
    from openai import OpenAIError

    try:
        return _list_models(selected)
    except (OpenAIError, NotImplementedError, OSError):
        return []


def _save_user_settings(
    runtime: str,
    pattern: str,
    scenario: str,
    expand_tools: bool = False,
    show_thinking: bool = True,
) -> None:
    validated = UserSettings.model_validate(
        {
            "runtime": runtime,
            "pattern": pattern,
            "scenario": scenario,
            "expand_tools": expand_tools,
            "show_thinking": show_thinking,
        }
    )
    save_settings(config_path(), validated)


def _save_profile_update(updated: LLMConfig) -> None:
    directory = config_path()
    profiles = load_profiles(directory).profiles
    if updated.profile_name in profiles:
        save_profile(directory, updated.profile_name, updated.profile)


def _save_default_profile(profile_name: str) -> None:
    set_default_profile(config_path(), profile_name)


def _interactive_login(current_name: str) -> LLMConfig | None:
    profiles = load_profiles(config_path()).profiles
    if not profiles:
        return _setup(current_name or "default", True)
    choices = [
        questionary.Choice(
            f"Edit '{name}' ({prof.provider_id} · {prof.model})",
            value=name,
        )
        for name, prof in profiles.items()
    ]
    choices.append(questionary.Choice("Create new profile...", value="__new__"))
    picked = questionary.select("Connection profile", choices=choices).unsafe_ask()
    if picked is None:
        return None
    if picked == "__new__":
        entered = _prompt("New profile name", "default").strip()
        if not entered:
            raise ValueError("Profile name cannot be empty.")
        return _setup(entered, True)
    return _setup(str(picked), True)


def _prompt_iata(label: str, default: str = "") -> str:
    while True:
        raw = _prompt(label, default).strip().upper()
        if len(raw) == 3 and raw.isalpha():
            return raw
        typer.echo("Enter a 3-letter airport code (for example SGN).", err=True)


def _prompt_date(label: str, default: str = "") -> date:
    while True:
        raw = _prompt(label, default).strip()
        try:
            return date.fromisoformat(raw)
        except ValueError:
            typer.echo("Enter a date in YYYY-MM-DD format.", err=True)


def _prompt_vnd(label: str, default: str = "") -> int:
    while True:
        raw = _prompt(label, default)
        try:
            return parse_vnd(raw)
        except ValueError as exc:
            typer.echo(str(exc), err=True)


def _prompt_optional_time(label: str, default: str = "") -> time | None:
    while True:
        raw = _prompt(label, default).strip()
        if not raw:
            return None
        try:
            return time.fromisoformat(raw)
        except ValueError:
            typer.echo("Enter time as HH:MM (or leave blank for any).", err=True)


def _prompt_clarification_field(field: str) -> str | int:
    if field == "max_price_vnd":
        return _prompt_vnd("Max price (VND, e.g. 2000000 or 2tr)")
    if field in {"origin", "destination"}:
        return _prompt_iata(f"{field.capitalize()} (3-letter IATA, e.g. SGN)")
    if field == "departure_date":
        return _prompt_date("Departure date (YYYY-MM-DD)").isoformat()
    return _prompt(field)


def _pick_airport(
    label: str, default: str = "SGN", *, exclude: str | None = None
) -> str:
    choices = [
        questionary.Choice(f"{code} - {desc}", value=code)
        for code, desc in AIRPORTS
        if code != exclude
    ]
    choices.append(
        questionary.Choice("Other (enter 3-letter IATA)...", value="__custom__")
    )
    picked = questionary.select(label, choices=choices).unsafe_ask()
    if picked is None:
        raise KeyboardInterrupt
    if picked != "__custom__":
        return str(picked)
    while True:
        entered = _prompt_iata(
            f"{label} (3-letter IATA)", default if default != exclude else ""
        )
        if entered != exclude:
            return entered
        typer.echo("Origin and destination must differ.", err=True)


def _pick_departure_date(default: str = "") -> date:
    today = date.today()
    presets = [
        questionary.Choice(
            f"Tomorrow ({(today + timedelta(days=1)).isoformat()})",
            value=(today + timedelta(days=1)).isoformat(),
        ),
        questionary.Choice(
            f"In 3 days ({(today + timedelta(days=3)).isoformat()})",
            value=(today + timedelta(days=3)).isoformat(),
        ),
        questionary.Choice(
            f"In 7 days ({(today + timedelta(days=7)).isoformat()})",
            value=(today + timedelta(days=7)).isoformat(),
        ),
        questionary.Choice("Enter custom date (YYYY-MM-DD)...", value="__custom__"),
    ]
    picked = questionary.select("Departure date", choices=presets).unsafe_ask()
    if picked is None:
        raise KeyboardInterrupt
    if picked == "__custom__":
        return _prompt_date(
            "Departure date (YYYY-MM-DD)",
            default or (today + timedelta(days=3)).isoformat(),
        )
    return date.fromisoformat(str(picked))


def _pick_max_price(default: int = 2_000_000) -> int:
    choices = [
        questionary.Choice("1,500,000 VND (1.5tr)", value=1_500_000),
        questionary.Choice("2,000,000 VND (2tr)", value=2_000_000),
        questionary.Choice("2,500,000 VND (2.5tr)", value=2_500_000),
        questionary.Choice("3,500,000 VND (3.5tr)", value=3_500_000),
        questionary.Choice("Enter custom VND amount...", value=-1),
    ]
    picked = questionary.select("Max price", choices=choices).unsafe_ask()
    if picked is None:
        raise KeyboardInterrupt
    if picked == -1:
        return _prompt_vnd("Max price (VND, e.g. 2000000 or 2tr)", str(default))
    return int(picked)


def _pick_depart_before(default: str = "") -> time | None:
    choices = [
        questionary.Choice("Any time", value="__any__"),
        questionary.Choice("Morning (before 09:00)", value="09:00"),
        questionary.Choice("Midday (before 12:00)", value="12:00"),
        questionary.Choice("Evening (before 18:00)", value="18:00"),
        questionary.Choice("Enter custom time (HH:MM)...", value="__custom__"),
    ]
    picked = questionary.select("Depart before", choices=choices).unsafe_ask()
    if picked is None:
        raise KeyboardInterrupt
    if picked == "__any__":
        return None
    if picked == "__custom__":
        return _prompt_optional_time("Depart before (HH:MM, optional)", default)
    return time.fromisoformat(str(picked))


def _pick_airline(default: str = "") -> str | None:
    choices = [
        questionary.Choice("Any airline", value="__any__"),
        *(
            questionary.Choice(f"{code} - {desc}", value=code)
            for code, desc in AIRLINES
        ),
        questionary.Choice("Other airline code...", value="__custom__"),
    ]
    picked = questionary.select("Preferred airline", choices=choices).unsafe_ask()
    if picked is None:
        raise KeyboardInterrupt
    if picked == "__any__":
        return None
    if picked == "__custom__":
        return _prompt("Preferred airline code (optional)", default).strip() or None
    return str(picked)


def _pick_policy(max_price: int | None) -> PermissionPolicy:
    choices = [
        questionary.Choice("Require approval before every payment", value="always"),
        questionary.Choice(
            "Auto-pay refundable fares within max price", value="auto_max"
        ),
        questionary.Choice("Set custom auto-pay limit...", value="custom"),
    ]
    picked = questionary.select(
        "Payment permission policy", choices=choices
    ).unsafe_ask()
    if picked is None:
        raise KeyboardInterrupt
    auto_limit: int | None = None
    if picked == "auto_max":
        auto_limit = max_price or 2_000_000
    elif picked == "custom":
        auto_limit = _prompt_vnd("Auto-pay max VND", str(max_price or 2_000_000))
    return PermissionPolicy(
        allow_hold=True,
        allow_cancel_hold=True,
        auto_pay_max_vnd=auto_limit,
        require_nonrefundable_approval=True,
    )


def _collect_book_draft(initial: RequestDraft | None = None) -> RequestDraft:
    default_date = (
        initial.departure_date.isoformat()
        if initial and initial.departure_date
        else (date.today() + timedelta(days=3)).isoformat()
    )
    origin = _pick_airport(
        "Origin airport",
        initial.origin if initial and initial.origin else "SGN",
    )
    destination = _pick_airport(
        "Destination airport",
        initial.destination if initial and initial.destination else "DAD",
        exclude=origin,
    )
    dep_date = _pick_departure_date(default_date)
    max_price = _pick_max_price(
        initial.max_price_vnd if initial and initial.max_price_vnd else 2_000_000
    )
    depart_before = _pick_depart_before(
        initial.depart_before.strftime("%H:%M")
        if initial and initial.depart_before
        else ""
    )
    preferred_airline = _pick_airline(
        initial.preferred_airline if initial and initial.preferred_airline else ""
    )
    return RequestDraft(
        request_id=initial.request_id if initial else f"REQ-{uuid4().hex[:6].upper()}",
        passenger_id=initial.passenger_id if initial else "USER",
        origin=origin,
        destination=destination,
        departure_date=dep_date,
        depart_before=depart_before,
        max_price_vnd=max_price,
        preferred_airline=preferred_airline,
        policy=initial.policy
        if initial
        else PermissionPolicy(
            allow_hold=True,
            allow_cancel_hold=True,
            auto_pay_max_vnd=None,
            require_nonrefundable_approval=True,
        ),
    )


def _edit_draft_field(draft: RequestDraft) -> RequestDraft:
    while True:
        choice = questionary.select(
            "Select field to edit",
            choices=[
                questionary.Choice(
                    f"Origin             {draft.origin or 'missing'}", value="origin"
                ),
                questionary.Choice(
                    f"Destination        {draft.destination or 'missing'}",
                    value="destination",
                ),
                questionary.Choice(
                    f"Departure date     {draft.departure_date.isoformat() if draft.departure_date else 'missing'}",
                    value="departure_date",
                ),
                questionary.Choice(
                    f"Max price          {f'{draft.max_price_vnd:,} VND' if draft.max_price_vnd else 'missing'}",
                    value="max_price_vnd",
                ),
                questionary.Choice(
                    f"Depart before      {draft.depart_before.strftime('%H:%M') if draft.depart_before else 'Any'}",
                    value="depart_before",
                ),
                questionary.Choice(
                    f"Preferred airline  {draft.preferred_airline or 'Any'}",
                    value="preferred_airline",
                ),
                questionary.Choice("Payment policy", value="policy"),
                questionary.Choice("Done editing", value="done"),
            ],
        ).unsafe_ask()
        if choice is None or choice == "done":
            return draft
        if choice == "origin":
            new_origin = _pick_airport(
                "Origin airport", draft.origin or "SGN", exclude=draft.destination
            )
            draft = draft.model_copy(update={"origin": new_origin})
        elif choice == "destination":
            new_dest = _pick_airport(
                "Destination airport", draft.destination or "DAD", exclude=draft.origin
            )
            draft = draft.model_copy(update={"destination": new_dest})
        elif choice == "departure_date":
            draft = draft.model_copy(
                update={
                    "departure_date": _pick_departure_date(
                        draft.departure_date.isoformat() if draft.departure_date else ""
                    )
                }
            )
        elif choice == "max_price_vnd":
            draft = draft.model_copy(
                update={
                    "max_price_vnd": _pick_max_price(draft.max_price_vnd or 2_000_000)
                }
            )
        elif choice == "depart_before":
            draft = draft.model_copy(
                update={
                    "depart_before": _pick_depart_before(
                        draft.depart_before.strftime("%H:%M")
                        if draft.depart_before
                        else ""
                    )
                }
            )
        elif choice == "preferred_airline":
            draft = draft.model_copy(
                update={
                    "preferred_airline": _pick_airline(draft.preferred_airline or "")
                }
            )
        elif choice == "policy":
            draft = draft.model_copy(
                update={"policy": _pick_policy(draft.max_price_vnd)}
            )


def _print_booking_guidance() -> None:
    airports = ", ".join(f"{code} ({label})" for code, label in AIRPORTS)
    airlines = ", ".join(f"{code} ({label})" for code, label in AIRLINES)
    console.print(
        f"Available simulated airports: {airports}", style="cyan", markup=False
    )
    console.print(
        f"Available simulated airlines: {airlines}", style="cyan", markup=False
    )
    console.print(
        "Use /flights to view mock flights, /book for guided booking, "
        "or type e.g. 'Dat ve SGN di DAD ngay mai duoi 2tr'.",
        style="dim",
        markup=False,
    )


def _extract_request_with_spinner(text: str, selected: LLMConfig) -> RequestDraft:
    from flight_agent.llm.native import OpenAICompatibleModel

    model = OpenAICompatibleModel(selected, lambda: None)
    try:
        if _interactive():
            with console.status("Understanding request...", spinner="dots"):
                return extract_request(text, model)
        return extract_request(text, model)
    finally:
        if hasattr(model, "close"):
            model.close()


def _show_flights(target: str) -> None:
    cleaned = target.strip()
    if cleaned.lower() == "live":
        sample = RequestDraft(
            request_id="PREVIEW",
            passenger_id="USER",
            origin="SGN",
            destination="DAD",
            departure_date=date.today() + timedelta(days=3),
            max_price_vnd=2_000_000,
        )
        render_flights_catalog(
            console,
            "Simulated Live Catalog (sample SGN -> DAD)",
            build_live_catalog(sample).flights,
            show_reference=True,
        )
        return
    case = load_scenario(cleaned.upper())
    render_flights_catalog(
        console,
        f"Scenario {case.inputs.id}: {case.inputs.description}",
        case.inputs.flights,
        show_reference=True,
    )


def _confirm_and_run_draft(
    runtime: str,
    pattern: str,
    draft: RequestDraft,
    selected: LLMConfig,
    *,
    expand_tools: bool = False,
    show_thinking: bool = True,
    on_usage: Callable[[int, int], None] | None = None,
    on_toggle: Callable[[bool, bool], None] | None = None,
    on_trace: Callable[[list[TraceEvent]], None] | None = None,
) -> None:
    while True:
        render_request_confirmation(console, draft)
        action = questionary.select(
            "Proceed with this booking request?",
            choices=[
                "Confirm and run",
                "Preview simulated flights",
                "Edit a field",
                "Cancel",
            ],
        ).unsafe_ask()
        if action == "Confirm and run":
            break
        if action == "Preview simulated flights":
            render_flights_catalog(
                console,
                "Simulated flights for this request",
                build_live_catalog(draft).flights,
                show_reference=True,
            )
            continue
        if action == "Edit a field":
            draft = _edit_draft_field(draft)
            continue
        typer.echo("Request cancelled.")
        return

    _run_inputs(
        runtime,
        pattern,
        build_live_catalog(draft),
        selected,
        False,
        False,
        show_transcript=True,
        expand_tools=expand_tools,
        show_thinking=show_thinking,
        on_usage=on_usage,
        on_toggle=on_toggle,
        on_trace=on_trace,
    )


def _run_freeform_request(
    runtime: str,
    pattern: str,
    text: str,
    selected: LLMConfig,
    *,
    json_output: bool = False,
    non_interactive: bool = False,
    auto_confirm_request: bool = False,
    expand_tools: bool = False,
    show_thinking: bool = True,
    on_usage: Callable[[int, int], None] | None = None,
    on_toggle: Callable[[bool, bool], None] | None = None,
    on_trace: Callable[[list[TraceEvent]], None] | None = None,
) -> None:
    try:
        draft = _extract_request_with_spinner(text, selected)
    except ValueError as exc:
        if non_interactive:
            raise
        console.print(str(exc), style="yellow", markup=False)
        _print_booking_guidance()
        return

    if is_empty_draft(draft) and not non_interactive:
        console.print(
            "No route, date, or budget detected in your message.",
            style="yellow",
            markup=False,
        )
        _print_booking_guidance()
        return

    if non_interactive:
        if not auto_confirm_request:
            if json_output:
                output(
                    {
                        "status": "AWAITING_CONFIRMATION",
                        "request_draft": draft.model_dump(mode="json"),
                    }
                )
            else:
                render_request_confirmation(console, draft)
                typer.echo(
                    "Extracted booking request requires confirmation. "
                    "Re-run interactively or pass --yes to confirm constraints "
                    "(payment still requires approval).",
                    err=True,
                )
            raise typer.Exit(3)
        _run_inputs(
            runtime,
            pattern,
            build_live_catalog(draft),
            selected,
            json_output,
            True,
            show_transcript=False,
            on_usage=on_usage,
        )
        return

    _confirm_and_run_draft(
        runtime,
        pattern,
        draft,
        selected,
        expand_tools=expand_tools,
        show_thinking=show_thinking,
        on_usage=on_usage,
        on_toggle=on_toggle,
        on_trace=on_trace,
    )


def _run_book_form(
    runtime: str,
    pattern: str,
    selected: LLMConfig,
    *,
    expand_tools: bool = False,
    show_thinking: bool = True,
    on_usage: Callable[[int, int], None] | None = None,
    on_toggle: Callable[[bool, bool], None] | None = None,
    on_trace: Callable[[list[TraceEvent]], None] | None = None,
) -> None:
    draft = _collect_book_draft()
    _confirm_and_run_draft(
        runtime,
        pattern,
        draft,
        selected,
        expand_tools=expand_tools,
        show_thinking=show_thinking,
        on_usage=on_usage,
        on_toggle=on_toggle,
        on_trace=on_trace,
    )


@app.callback(invoke_without_command=True)
def entry(
    ctx: typer.Context,
    print_mode: Annotated[
        bool,
        typer.Option("--print", "-p", help="Run one booking or scenario and exit."),
    ] = False,
    request: Annotated[
        str | None,
        typer.Option(
            "--request",
            "-r",
            help="Natural-language flight booking request.",
        ),
    ] = None,
    scenario: Annotated[
        str | None, typer.Option("--scenario", "-s", help="Scenario ID (B01-B20).")
    ] = None,
    runtime: Annotated[
        str | None,
        typer.Option(help="Execution runtime (scratch or framework)."),
    ] = None,
    pattern: Annotated[
        str | None,
        typer.Option(help="Agent pattern (react, plan-execute, or hybrid)."),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option(
            "--model", "-m", help="Override model ID for this run or session."
        ),
    ] = None,
    profile: Annotated[
        str | None, typer.Option(help="Saved connection profile name.")
    ] = None,
    json_output: Annotated[
        bool, typer.Option("--json", help="JSON output in print mode.")
    ] = False,
    yes: Annotated[
        bool,
        typer.Option(
            "--yes",
            "-y",
            help="Confirm extracted constraints in --print --request mode (never auto-approves payment).",
        ),
    ] = False,
    list_models_flag: Annotated[
        bool,
        typer.Option(
            "--list-models",
            help="List available models from the configured endpoint and exit.",
        ),
    ] = False,
    offline: Annotated[bool, typer.Option(hidden=True)] = False,
    live: Annotated[bool, typer.Option(hidden=True)] = False,
    show_version: Annotated[
        bool, typer.Option("--version", "-v", help="Show version and exit.")
    ] = False,
) -> None:
    if show_version:
        typer.echo(f"flight-agent {version('flight-agent')}")
        raise typer.Exit()
    if ctx.invoked_subcommand is not None:
        return
    if list_models_flag:
        models_list(profile)
        return

    saved = load_settings(config_path())
    resolved_runtime = runtime or saved.runtime
    resolved_pattern = pattern or saved.pattern
    resolved_scenario = scenario or saved.scenario

    if print_mode:
        if request is not None:
            if offline:
                fail("Cannot combine --request with --offline.")
            if not any(
                choice.runtime == resolved_runtime
                and choice.pattern == resolved_pattern
                for choice in VARIANTS
            ):
                fail("Unknown runtime or pattern.")
            try:
                selected = _apply_model_override(_configured(profile, False), model)
                assert isinstance(selected, LLMConfig)
                _run_freeform_request(
                    resolved_runtime,
                    resolved_pattern,
                    request,
                    selected,
                    json_output=json_output,
                    non_interactive=True,
                    auto_confirm_request=yes,
                )
            except (ConfigurationError, ValueError, FileNotFoundError) as exc:
                fail(str(exc))
            except ModelError as exc:
                fail(f"Model error ({exc.category}).", 4)
            except KeyboardInterrupt:
                fail(
                    "Run interrupted. Review the simulated booking state before retrying.",
                    130,
                )
            return
        _run_command(
            resolved_runtime,
            resolved_pattern,
            resolved_scenario,
            offline,
            live,
            profile,
            json_output,
            True,
            model=model,
        )
        return

    if not _interactive():
        typer.echo(ctx.get_help())
        return
    if json_output:
        fail("Use --print with --json.")
    if offline and live:
        fail("Choose one of --offline and --live.")
    if not any(
        choice.runtime == resolved_runtime and choice.pattern == resolved_pattern
        for choice in VARIANTS
    ):
        fail("Unknown runtime or pattern.")
    if offline:
        fail("Use --offline with --print for verification.")

    connection: LLMConfig | None = None
    try:
        saved_name = profile or load_profiles(config_path()).default_profile
        if saved_name or live:
            loaded = _configured(saved_name, False)
            if isinstance(loaded, LLMConfig):
                connection = loaded
    except ConfigurationError as error:
        if live or profile:
            fail(str(error))
        typer.echo(f"Could not load the default profile: {error}", err=True)

    if model is not None:
        if connection is None:
            fail("Use --model with a configured profile.")
        overridden = _apply_model_override(connection, model)
        assert isinstance(overridden, LLMConfig)
        connection = overridden

    last_trace: list[TraceEvent] = []

    def record_trace(events: list[TraceEvent]) -> None:
        last_trace[:] = events

    def sync_toggle(expand_tools: bool, show_thinking: bool) -> None:
        session.sync_display_flags(expand_tools, show_thinking)

    session = SlashSession(
        setup=_setup,
        run_booking=lambda selected_runtime, selected_pattern, selected_scenario, settings: (
            _run(
                selected_runtime,
                selected_pattern,
                selected_scenario,
                settings,
                False,
                False,
                show_transcript=True,
                expand_tools=session.expand_tools,
                show_thinking=session.show_thinking,
                on_usage=session.record_usage,
                on_toggle=sync_toggle,
                on_trace=record_trace,
            )
        ),
        test_connection=_test_connection,
        run_benchmark=lambda bench_profile, selected, resume, pilot: _benchmark(
            selected,
            profile=bench_profile,
            resume=resume,
            pilot_id=pilot,
            show_progress=True,
        ),
        runtime=resolved_runtime,
        pattern=resolved_pattern,
        scenario=resolved_scenario,
        expand_tools=saved.expand_tools,
        show_thinking=saved.show_thinking,
        version=version("flight-agent"),
        connection=connection,
        list_models=_list_models_safe,
        on_settings_change=_save_user_settings,
        on_profile_update=_save_profile_update,
        on_default_profile_change=_save_default_profile,
        run_request=lambda selected_runtime, selected_pattern, text, settings: (
            _run_freeform_request(
                selected_runtime,
                selected_pattern,
                text,
                settings,
                expand_tools=session.expand_tools,
                show_thinking=session.show_thinking,
                on_usage=session.record_usage,
                on_toggle=sync_toggle,
                on_trace=record_trace,
            )
        ),
        run_book_form=lambda selected_runtime, selected_pattern, settings: (
            _run_book_form(
                selected_runtime,
                selected_pattern,
                settings,
                expand_tools=session.expand_tools,
                show_thinking=session.show_thinking,
                on_usage=session.record_usage,
                on_toggle=sync_toggle,
                on_trace=record_trace,
            )
        ),
        show_flights=_show_flights,
        show_last_trace=lambda: render_trace_details(console, last_trace),
        login_picker=_interactive_login,
        initial_request=request,
    )
    session.serve()


@config_app.command("setup")
def config_setup(name: str = "default") -> None:
    try:
        _setup(name)
    except (ConfigurationError, ValidationError) as exc:
        fail(
            str(exc)
            if isinstance(exc, ConfigurationError)
            else "Invalid profile settings"
        )
    except KeyboardInterrupt:
        fail("Setup cancelled.", 130)
    except ModelError as exc:
        fail(f"Compatibility check stopped ({exc.category}).", 4)


@config_app.command("edit")
def config_edit(name: str = "default") -> None:
    try:
        _setup(name, editing=True)
    except (ConfigurationError, ValidationError) as exc:
        fail(
            str(exc)
            if isinstance(exc, ConfigurationError)
            else "Invalid profile settings"
        )
    except KeyboardInterrupt:
        fail("Edit cancelled.", 130)
    except ModelError as exc:
        fail(f"Compatibility check stopped ({exc.category}).", 4)


@config_app.command("show")
def config_show(profile: str | None = None) -> None:
    try:
        selected = _configured(profile, False)
        output(
            selected.public()
            if isinstance(selected, LLMConfig)
            else selected.model_dump()
        )
    except ConfigurationError as exc:
        fail(str(exc))


@config_app.command("reset")
def config_reset(name: str = "default", yes: bool = False) -> None:
    if not yes and (
        not _interactive() or not typer.confirm(f"Reset saved profile {name}?")
    ):
        fail("Reset cancelled. Use --yes for noninteractive reset.")
    try:
        reset_profile(config_path(), name)
    except (ConfigurationError, OSError) as exc:
        fail(str(exc))


def _test_connection(selected: LLMConfig) -> None:
    report = check_compatibility(selected)
    write_json(
        config_path() / "compatibility.json",
        {**report, "verified_at": datetime.now(UTC).isoformat()},
    )
    output(report)


@config_app.command("test")
def config_test(profile: str | None = None) -> None:
    try:
        selected = _configured(profile, False)
        assert isinstance(selected, LLMConfig)
        _test_connection(selected)
    except ConfigurationError as exc:
        fail(str(exc))
    except ModelError as exc:
        fail(f"Compatibility check stopped ({exc.category}).", 4)


@models_app.command("list")
def models_list(profile: str | None = None) -> None:
    from openai import OpenAIError

    try:
        selected = _configured(profile, False)
        assert isinstance(selected, LLMConfig)
        output(_list_models(selected))
    except ConfigurationError as exc:
        fail(str(exc))
    except (OpenAIError, NotImplementedError):
        fail("Model listing was unavailable. Enter a known model ID in the profile.", 4)


def _run_command(
    runtime: str,
    pattern: str,
    scenario: str,
    offline: bool,
    live: bool,
    profile: str | None,
    json_output: bool,
    non_interactive: bool,
    *,
    model: str | None = None,
) -> None:
    if offline and live:
        fail("Choose one of --offline and --live.")
    if offline and model is not None:
        fail("Cannot combine --model with --offline.")
    try:
        selected = _apply_model_override(_configured(profile, offline), model)
        _run(
            runtime,
            pattern,
            scenario,
            selected,
            json_output,
            non_interactive,
        )
    except (ConfigurationError, ValueError, FileNotFoundError) as exc:
        fail(str(exc))
    except KeyboardInterrupt:
        fail(
            "Run interrupted. Review the simulated booking state before retrying.", 130
        )


@app.command(help="Run one scenario directly (same runner as flight-agent -p).")
def run(
    runtime: str = "scratch",
    pattern: str = "react",
    scenario: Annotated[str, typer.Option("--scenario", "-s")] = "B01",
    model: Annotated[str | None, typer.Option("--model", "-m")] = None,
    offline: Annotated[bool, typer.Option(hidden=True)] = False,
    live: Annotated[bool, typer.Option(hidden=True)] = False,
    profile: str | None = None,
    json_output: Annotated[bool, typer.Option("--json")] = False,
    non_interactive: bool = False,
) -> None:
    _run_command(
        runtime,
        pattern,
        scenario,
        offline,
        live,
        profile,
        json_output,
        non_interactive,
        model=model,
    )


def _ask_approval(handoff: Handoff) -> bool:
    picked = questionary.select(
        handoff.question,
        choices=[
            questionary.Choice("Approve payment", value=True),
            questionary.Choice("Deny payment", value=False),
        ],
    ).unsafe_ask()
    return bool(picked)


def _run(
    runtime: str,
    pattern: str,
    scenario: str,
    selected: LLMConfig | FakeConfig,
    json_output: bool,
    non_interactive: bool,
    *,
    show_transcript: bool = False,
    expand_tools: bool = False,
    show_thinking: bool = True,
    on_usage: Callable[[int, int], None] | None = None,
    on_toggle: Callable[[bool, bool], None] | None = None,
    on_trace: Callable[[list[TraceEvent]], None] | None = None,
) -> None:
    case = load_scenario(scenario)
    _run_inputs(
        runtime,
        pattern,
        case.inputs,
        selected,
        json_output,
        non_interactive,
        human_script=case.human_script,
        show_transcript=show_transcript,
        expand_tools=expand_tools,
        show_thinking=show_thinking,
        on_usage=on_usage,
        on_toggle=on_toggle,
        on_trace=on_trace,
    )


def _run_inputs(
    runtime: str,
    pattern: str,
    inputs: ScenarioInputs,
    selected: LLMConfig | FakeConfig,
    json_output: bool,
    non_interactive: bool,
    *,
    human_script: tuple[dict[str, Any], ...] = (),
    show_transcript: bool = False,
    expand_tools: bool = False,
    show_thinking: bool = True,
    on_usage: Callable[[int, int], None] | None = None,
    on_toggle: Callable[[bool, bool], None] | None = None,
    on_trace: Callable[[list[TraceEvent]], None] | None = None,
) -> None:
    variant = next(
        (
            variant
            for variant in VARIANTS
            if variant.runtime == runtime and variant.pattern == pattern
        ),
        None,
    )
    if variant is None:
        fail("Unknown runtime or pattern.")
    transcript = (
        BookingTranscript(
            console,
            on_usage=on_usage,
            expand_tools=expand_tools,
            show_thinking=show_thinking,
            on_toggle=on_toggle,
        )
        if show_transcript
        else None
    )
    if transcript is not None and isinstance(selected, LLMConfig):
        console.print(
            f"{inputs.id} | {variant} | {selected.profile.model}",
            style="cyan",
            markup=False,
        )
    session = open_run(
        variant, inputs, selected, on_event=transcript.emit if transcript else None
    )
    try:
        with LiveKeyWatcher(transcript):
            result = session.start(inputs.request_draft)
        responses = iter(human_script)
        while result.handoff is not None and result.status.paused:
            handoff = result.handoff
            supplied: dict[str, Any] | None
            if _interactive() and not non_interactive:
                if handoff.kind == "approval":
                    render_approval(console, handoff)
                    supplied = {"approved": _ask_approval(handoff)}
                else:
                    missing = handoff.relevant_state.get("missing_fields")
                    assert isinstance(missing, list)
                    supplied = {
                        field: _prompt_clarification_field(field)
                        for field in missing
                        if isinstance(field, str)
                    }
            elif isinstance(selected, FakeConfig):
                supplied = next(responses, None)
                if supplied is None:
                    break
            else:
                break
            with LiveKeyWatcher(transcript):
                result = session.resume(response_for(handoff, supplied))
        if on_trace is not None:
            on_trace(list(session.evidence().trace))
        if json_output:
            output(result.model_dump(mode="json"))
        elif show_transcript:
            render_result(console, result, transcript)
        else:
            console.print(f"Simulation | {variant}", markup=False)
            console.print(result.summary, markup=False)
            if result.handoff:
                for effect in result.handoff.side_effects:
                    console.print(effect, markup=False)
        if result.status.value not in {"COMPLETED", "NO_FEASIBLE_OPTION"}:
            raise typer.Exit(
                3
                if result.status.paused or result.status.value == "APPROVAL_DENIED"
                else 4
            )
    finally:
        if transcript is not None:
            transcript.stop()
        session.close()


@app.command(help="Run a benchmark profile across all 6 variants.")
def benchmark(
    profile: str = "smoke",
    offline: Annotated[bool, typer.Option(hidden=True)] = False,
    live: Annotated[bool, typer.Option(hidden=True)] = False,
    connection: str | None = None,
    resume: str | None = None,
    seed: int = 42,
    scenario: Annotated[list[str] | None, typer.Option()] = None,
    variant: Annotated[list[str] | None, typer.Option()] = None,
    repetitions: int | None = None,
    output_dir: Path = Path("artifacts/experiments"),
    pilot_id: str | None = None,
    concurrency: int = 1,
    input_usd_per_million: float | None = None,
    output_usd_per_million: float | None = None,
) -> None:
    if offline and live:
        fail("Choose one of --offline and --live.")
    if (input_usd_per_million is None) != (output_usd_per_million is None) or any(
        rate is not None and rate < 0
        for rate in (input_usd_per_million, output_usd_per_million)
    ):
        fail("Provide both nonnegative USD rates or omit both.")
    if profile not in PROFILES:
        fail(f"Choose profile: {', '.join(PROFILES)}")
    try:
        selected = _configured(connection, offline)
        _benchmark(
            selected,
            profile=profile,
            resume=resume,
            seed=seed,
            scenario=scenario,
            variant=variant,
            repetitions=repetitions,
            output_dir=output_dir,
            pilot_id=pilot_id,
            concurrency=concurrency,
            input_usd_per_million=input_usd_per_million,
            output_usd_per_million=output_usd_per_million,
        )
    except (ValueError, OSError) as exc:
        fail(str(exc))
    except KeyboardInterrupt:
        fail(
            "Benchmark interrupted. The run directory retains completed attempts.", 130
        )


def _benchmark(
    selected: LLMConfig | FakeConfig,
    *,
    profile: str = "smoke",
    resume: str | None = None,
    seed: int = 42,
    scenario: list[str] | None = None,
    variant: list[str] | None = None,
    repetitions: int | None = None,
    output_dir: Path = Path("artifacts/experiments"),
    pilot_id: str | None = None,
    concurrency: int = 1,
    input_usd_per_million: float | None = None,
    output_usd_per_million: float | None = None,
    show_progress: bool = False,
) -> None:
    live = isinstance(selected, LLMConfig)
    if isinstance(selected, LLMConfig):
        require_live_profile(selected, config_path())
    runner = BenchmarkRunner(output_dir)

    def _report_progress(idx: int, total: int, key: RunKey, label: str) -> None:
        style = (
            "green" if label == "PASS" else ("dim" if label == "SKIPPED" else "yellow")
        )
        console.print(
            f"  [{idx}/{total}] {key.scenario_id} · {key.variant} · {label}",
            style=style,
            markup=False,
        )

    progress_cb = _report_progress if show_progress else None
    if resume:
        result = runner.resume(resume, selected, on_progress=progress_cb)
    else:
        settings = (
            selected.public()
            if isinstance(selected, LLMConfig)
            else selected.model_dump()
        )
        settings.update(
            benchmark_scenarios=scenario or [],
            benchmark_variants=variant or [],
            benchmark_repetitions=repetitions,
        )
        if input_usd_per_million is not None:
            settings["benchmark_usd_per_million"] = [
                input_usd_per_million,
                output_usd_per_million,
            ]
        manifest = build_manifest(
            profile,
            settings,
            offline=not live,
            seed=seed,
            scenarios=tuple(scenario or ()),
            variants=tuple(variant or ()),
            repetitions=repetitions,
            concurrency=concurrency,
        )
        if live:
            require_pilot(output_dir, pilot_id, manifest)
            if pilot_id:
                manifest = manifest.model_copy(
                    update={"inputs": {**manifest.inputs, "pilot_id": pilot_id}}
                )
        result = runner.run(manifest, selected, on_progress=progress_cb)
    output(result)
    if result["assessed"] != result["planned"]:
        raise typer.Exit(4)
