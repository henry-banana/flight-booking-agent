import shutil
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from time import monotonic
from typing import Literal

import questionary
import typer
from prompt_toolkit import PromptSession
from prompt_toolkit.completion import CompleteEvent, Completer, Completion
from prompt_toolkit.document import Document
from prompt_toolkit.formatted_text import FormattedText
from prompt_toolkit.history import FileHistory, History, InMemoryHistory
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.styles import Style
from pydantic import ValidationError

from flight_agent.configuration.loader import (
    ConfigSources,
    config_path,
    load_profiles,
    resolve_config,
)
from flight_agent.configuration.models import LLMConfig
from flight_agent.environment.scenarios import load_scenario
from flight_agent.evaluation.manifest import PROFILES
from flight_agent.llm.contracts import ModelError

from .transcript import format_tokens
from .widgets import can_use_tui_picker, fuzzy_match, pick_model_searchable

SCENARIOS = tuple(f"B{number:02d}" for number in range(1, 21))
MANUAL_MODEL_CHOICE = "Enter model ID manually..."

COMMANDS = {
    "/book": "Book with guided airport/airline/fare picker.",
    "/flights": "Inspect simulated airports, airlines and scenario flights.",
    "/trace": "Inspect detailed events, thinking and tool data from the last run.",
    "/verbose": "Toggle expanded tool output (Ctrl+O).",
    "/thinking": "Toggle model thinking blocks (Ctrl+T).",
    "/login": "Configure or edit an endpoint, model and API key.",
    "/logout": "Disconnect the current session.",
    "/model": "Search and select a model ID for this session (Ctrl+L).",
    "/profile": "Switch saved connection profile and persist default.",
    "/test": "Test the current live connection on both adapters.",
    "/settings": "Choose runtime, pattern, scenario, display or profile limits.",
    "/runtime": "Switch runtime (scratch or framework).",
    "/pattern": "Switch agent pattern (react, plan-execute, hybrid).",
    "/scenario": "Choose the default scenario (B01-B20).",
    "/run": "Run the current scenario, or /run B11 to pick a different one.",
    "/benchmark": "Run a live pilot or an official benchmark.",
    "/resume": "Resume a benchmark by experiment ID.",
    "/session": "Show the current model and booking settings.",
    "/help": "Show commands.",
    "/quit": "Close the session.",
}

COMMAND_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Model & Connection", ("/login", "/profile", "/model", "/test", "/logout")),
    (
        "Agent & Booking",
        (
            "/book",
            "/flights",
            "/run",
            "/trace",
            "/verbose",
            "/thinking",
            "/settings",
            "/runtime",
            "/pattern",
            "/scenario",
        ),
    ),
    ("Benchmarks", ("/benchmark", "/resume")),
    ("Session", ("/session", "/help", "/quit")),
)

ALIASES = {
    "/config": "/login",
    "/status": "/session",
    "/exit": "/quit",
    "/inspect": "/trace",
}

_RUNTIME_CHOICES: tuple[tuple[str, str], ...] = (
    ("scratch", "Custom Python orchestration"),
    ("framework", "LangChain + LangGraph orchestration"),
)
_PATTERN_CHOICES: tuple[tuple[str, str], ...] = (
    ("react", "Reason + act step by step"),
    ("plan-execute", "Fixed validated plan"),
    ("hybrid", "Plan with review and replanning"),
)
_BENCHMARK_CHOICES: tuple[tuple[str, str], ...] = (
    ("smoke", "18 runs"),
    ("standard", "360 runs"),
    ("extended", "1200 runs"),
)
_TOGGLE_CHOICES: tuple[tuple[str, str], ...] = (
    ("on", "Enable"),
    ("off", "Disable"),
    ("toggle", "Flip current state"),
)

_PROMPT_STYLE = Style.from_dict(
    {
        "bottom-toolbar": "noreverse #888888",
        "toolbar": "noinherit #888888",
        "rule": "#414868",
        "prompt": "#7aa2f7 bold",
        "completion-menu.completion": "bg:#24283b #c0caf5",
        "completion-menu.completion.current": "bg:#3b4261 #ffffff bold",
        "completion-menu.meta.completion": "bg:#1f2335 #7aa2f7",
        "completion-menu.meta.completion.current": "bg:#3b4261 #c0caf5",
    }
)


class _ExitSession(Exception):
    pass


@lru_cache(maxsize=1)
def _scenario_descriptions() -> dict[str, str]:
    return {
        identifier: load_scenario(identifier).inputs.description
        for identifier in SCENARIOS
    }


class SlashCompleter(Completer):
    """Pi-style completer: only activates when the line starts with '/'."""

    def get_completions(
        self, document: Document, complete_event: CompleteEvent
    ) -> Iterable[Completion]:
        text = document.text_before_cursor.lstrip()
        if not text.startswith("/"):
            return
        if " " not in text:
            prefix = text[1:]
            scored: list[tuple[int, int, str, str]] = []
            for idx, (cmd, desc) in enumerate(COMMANDS.items()):
                ok, score = fuzzy_match(prefix, cmd[1:])
                if ok:
                    scored.append((score, idx, cmd, desc))
            scored.sort(key=lambda item: (item[0], item[1]))
            for _, _, cmd, desc in scored:
                yield Completion(cmd, start_position=-len(text), display_meta=desc)
            return

        cmd, _, rest = text.partition(" ")
        resolved = ALIASES.get(cmd.lower(), cmd.lower())
        arg = rest.lstrip()
        start_pos = -len(arg)
        scored_args: list[tuple[int, int, str, str]] = []
        for idx, (value, meta) in enumerate(_argument_options(resolved)):
            ok, score = fuzzy_match(arg, value)
            if ok:
                scored_args.append((score, idx, value, meta))
        scored_args.sort(key=lambda item: (item[0], item[1]))
        for _, _, value, meta in scored_args:
            yield Completion(value, start_position=start_pos, display_meta=meta)


def _argument_options(command: str) -> tuple[tuple[str, str], ...]:
    if command == "/runtime":
        return _RUNTIME_CHOICES
    if command == "/pattern":
        return _PATTERN_CHOICES
    if command in {"/scenario", "/run"}:
        return tuple(_scenario_descriptions().items())
    if command == "/flights":
        return (("live", "Preview current simulated live catalog"),) + tuple(
            _scenario_descriptions().items()
        )
    if command in {"/verbose", "/thinking"}:
        return _TOGGLE_CHOICES
    if command == "/benchmark":
        return _BENCHMARK_CHOICES
    if command == "/profile":
        try:
            profiles = load_profiles(config_path()).profiles
        except ValueError:
            return ()
        return tuple(
            (name, f"{prof.provider_id} · {prof.model}")
            for name, prof in profiles.items()
        )
    return ()


def _prompt_message() -> FormattedText:
    width = max(20, shutil.get_terminal_size((80, 24)).columns)
    return FormattedText([("class:rule", "─" * width + "\n"), ("class:prompt", "❯ ")])


def _read_prompt(
    session: PromptSession[str], bottom_toolbar: Callable[[], FormattedText]
) -> str:
    return session.prompt(_prompt_message(), bottom_toolbar=bottom_toolbar)


def _build_history() -> History:
    try:
        directory = config_path()
        directory.mkdir(parents=True, exist_ok=True)
        return FileHistory(str(directory / "history.txt"))
    except OSError:
        return InMemoryHistory()


def _pad_two_sides(left: str, right: str, width: int) -> str:
    gap = width - len(left) - len(right)
    if gap >= 2:
        return f"{left}{' ' * gap}{right}"
    return f"{left}  {right}"


def _parse_toggle(argument: str, current: bool, label: str) -> bool:
    arg = argument.strip().lower()
    if not arg or arg == "toggle":
        return not current
    if arg in {"on", "true", "1", "yes"}:
        return True
    if arg in {"off", "false", "0", "no"}:
        return False
    raise ValueError(f"{label} argument must be on, off, or toggle.")


@dataclass
class SlashSession:
    setup: Callable[[str, bool], LLMConfig | None]
    run_booking: Callable[[str, str, str, LLMConfig], None]
    test_connection: Callable[[LLMConfig], None]
    run_benchmark: Callable[[str, LLMConfig, str | None, str | None], None]
    version: str
    runtime: str = "scratch"
    pattern: str = "react"
    scenario: str = "B01"
    expand_tools: bool = False
    show_thinking: bool = True
    connection: LLMConfig | None = None
    list_models: Callable[[LLMConfig], list[str]] | None = None
    on_settings_change: Callable[..., None] | None = None
    on_profile_update: Callable[[LLMConfig], None] | None = None
    on_default_profile_change: Callable[[str], None] | None = None
    run_request: Callable[[str, str, str, LLMConfig], None] | None = None
    run_book_form: Callable[[str, str, LLMConfig], None] | None = None
    show_flights: Callable[[str], None] | None = None
    show_last_trace: Callable[[], None] | None = None
    login_picker: Callable[[str], LLMConfig | None] | None = None
    input_reader: Callable[[], str | None] | None = None
    initial_request: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    _last_interrupt: float = 0.0

    def record_usage(self, input_tokens: int, output_tokens: int) -> None:
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens

    def sync_display_flags(self, expand_tools: bool, show_thinking: bool) -> None:
        self.expand_tools = expand_tools
        self.show_thinking = show_thinking
        self._save_settings()

    def _save_settings(self) -> None:
        if self.on_settings_change is None:
            return
        try:
            self.on_settings_change(
                self.runtime,
                self.pattern,
                self.scenario,
                self.expand_tools,
                self.show_thinking,
            )
        except TypeError:
            self.on_settings_change(self.runtime, self.pattern, self.scenario)

    def serve(self) -> None:
        typer.secho("flight-agent ", fg=typer.colors.CYAN, bold=True, nl=False)
        typer.secho(f"v{self.version}", dim=True)
        typer.secho(
            "/ commands · Ctrl+L model · Ctrl+O tools · Ctrl+T thinking · Ctrl+C ×2 quit",
            dim=True,
        )
        if self.connection is not None:
            typer.echo(
                f"Connected: {self.connection.profile_name} · {self.connection.profile.model} "
                f"({self.connection.source})  ·  Simulated flights and payments"
            )
        else:
            typer.echo("Simulated flights and payments. Use /login to connect a model.")

        if self.initial_request:
            try:
                self._execute_line(self.initial_request)
            except _ExitSession:
                return

        prompt_session: PromptSession[str] | None = None
        if self.input_reader is None:
            kb = KeyBindings()

            @kb.add("c-l")
            def _open_model_picker(event: object) -> None:
                event.app.exit(result="/model")  # type: ignore[attr-defined]

            @kb.add("c-o")
            def _toggle_verbose(event: object) -> None:
                event.app.exit(result="/verbose toggle")  # type: ignore[attr-defined]

            @kb.add("c-t")
            def _toggle_thinking(event: object) -> None:
                event.app.exit(result="/thinking toggle")  # type: ignore[attr-defined]

            prompt_session = PromptSession(
                history=_build_history(),
                completer=SlashCompleter(),
                complete_while_typing=True,
                reserve_space_for_menu=6,
                key_bindings=kb,
                style=_PROMPT_STYLE,
            )

        while True:
            try:
                if self.input_reader is not None:
                    line = self.input_reader()
                else:
                    assert prompt_session is not None
                    line = _read_prompt(prompt_session, self.toolbar)
            except EOFError:
                break
            except KeyboardInterrupt:
                now = monotonic()
                if now - self._last_interrupt < 2.0:
                    break
                self._last_interrupt = now
                typer.echo("Press Ctrl+C again to exit (or Ctrl+D).")
                continue
            if line is None:
                break
            self._last_interrupt = 0.0
            try:
                self._execute_line(line)
            except _ExitSession:
                break

    def _execute_line(self, raw_line: str) -> None:
        stripped = raw_line.strip()
        if not stripped:
            return
        try:
            if stripped.startswith("/"):
                parts = stripped.split(maxsplit=1)
                command = ALIASES.get(parts[0].lower(), parts[0].lower())
                argument = parts[1] if len(parts) > 1 else ""
                if command == "/quit" and not argument:
                    raise _ExitSession
                self.dispatch(command, argument)
            elif " " not in stripped and stripped.upper() in SCENARIOS:
                self.dispatch("/run", stripped.upper())
            elif self.run_request is not None:
                self.run_request(self.runtime, self.pattern, stripped, self.settings())
            else:
                typer.echo(
                    "Enter a scenario ID (for example B01), or type /help.", err=True
                )
        except typer.Exit:
            pass  # A run exit status does not close the session.
        except (EOFError, KeyboardInterrupt):
            typer.echo("Command cancelled.")
        except ValidationError:
            typer.echo("Invalid settings. Check the values and try again.", err=True)
        except ModelError as error:
            typer.echo(f"Connection check stopped ({error.category}).", err=True)
        except ModuleNotFoundError as error:
            package = (error.name or "").split(".")[0]
            if package not in {
                "langchain",
                "langchain_core",
                "langchain_openai",
                "langgraph",
                "openai",
            }:
                raise
            typer.echo("Rebuild Flight Agent with its runtime dependencies.", err=True)
        except (OSError, ValueError) as error:
            typer.echo(str(error), err=True)

    def dispatch(self, command: str, argument: str) -> None:
        if (
            command
            in {
                "/help",
                "/session",
                "/test",
                "/logout",
                "/settings",
                "/book",
                "/trace",
            }
            and argument
        ):
            raise ValueError(f"Use {command} without an argument.")
        match command:
            case "/help":
                for group, names in COMMAND_GROUPS:
                    typer.secho(group, bold=True)
                    for name in names:
                        typer.echo(f"  {name:<12} {COMMANDS[name]}")
                typer.secho(
                    "Tip: type a booking request directly, /flights to see routes, or B01-B20.",
                    dim=True,
                )
            case "/session":
                typer.echo(self.status_line())
            case "/book":
                if self.run_book_form is None:
                    raise ValueError("Interactive booking form is unavailable.")
                self.run_book_form(self.runtime, self.pattern, self.settings())
            case "/flights":
                if self.show_flights is None:
                    raise ValueError("Flight catalog viewer is unavailable.")
                self.show_flights(argument.strip() or self.scenario)
            case "/trace":
                if self.show_last_trace is None:
                    raise ValueError("Trace viewer is unavailable.")
                self.show_last_trace()
            case "/verbose":
                self.expand_tools = _parse_toggle(
                    argument, self.expand_tools, "Tool output"
                )
                self._save_settings()
                typer.echo(
                    f"Tool output: {'expanded' if self.expand_tools else 'compact'}."
                )
            case "/thinking":
                self.show_thinking = _parse_toggle(
                    argument, self.show_thinking, "Thinking"
                )
                self._save_settings()
                typer.echo(
                    f"Thinking blocks: {'visible' if self.show_thinking else 'hidden'}."
                )
            case "/settings":
                self._settings_menu()
            case "/runtime":
                selected = choose("Runtime", ("scratch", "framework"), argument)
                if selected is not None:
                    self.runtime = selected
                    self._save_settings()
            case "/pattern":
                selected = choose(
                    "Pattern", ("react", "plan-execute", "hybrid"), argument
                )
                if selected is not None:
                    self.pattern = selected
                    self._save_settings()
            case "/scenario":
                selected = self.pick_scenario(argument)
                if selected is not None:
                    self.scenario = selected
                    self._save_settings()
            case "/login":
                if self.login_picker is not None and not argument:
                    connection = self.login_picker(
                        self.connection.profile_name if self.connection else ""
                    )
                else:
                    name = argument or (
                        self.connection.profile_name if self.connection else "default"
                    )
                    connection = self.setup(name, True)
                if connection is not None:
                    self.connection = connection
                    typer.echo(f"Using {connection.profile.model}.")
            case "/logout":
                self.connection = None
                typer.echo("Disconnected for this session.")
            case "/profile":
                profiles = tuple(load_profiles(config_path()).profiles)
                if not profiles:
                    raise ValueError(
                        "No saved profiles. Use /login to connect a model."
                    )
                profile_name = choose("Connection profile", profiles, argument)
                if profile_name is not None:
                    loaded = resolve_config(ConfigSources(profile_name=profile_name))
                    assert isinstance(loaded, LLMConfig)
                    self.connection = loaded
                    if self.on_default_profile_change is not None:
                        self.on_default_profile_change(profile_name)
                    typer.echo(
                        f"Switched to profile {profile_name} ({loaded.profile.model})."
                    )
            case "/model":
                self._select_model(argument)
            case "/test":
                self.test_connection(self.settings())
            case "/run":
                scenario = self.pick_scenario(argument) if argument else self.scenario
                if scenario is not None:
                    self.run_booking(
                        self.runtime, self.pattern, scenario, self.settings()
                    )
            case "/benchmark":
                self.benchmark(argument)
            case "/resume":
                if not argument:
                    raise ValueError("Use /resume EXPERIMENT_ID.")
                self.run_benchmark("smoke", self.settings(), argument, None)
            case _:
                if command.startswith("/"):
                    typer.echo(
                        "Unknown command. Type /help for available commands.", err=True
                    )
                else:
                    typer.echo(
                        "Enter a booking request, a scenario ID (B01), or /help.",
                        err=True,
                    )

    def _settings_menu(self) -> None:
        while True:
            current_model = (
                self.connection.profile.model if self.connection else "not connected"
            )
            choices = [
                questionary.Choice(f"Runtime      {self.runtime}", value="runtime"),
                questionary.Choice(f"Pattern      {self.pattern}", value="pattern"),
                questionary.Choice(f"Scenario     {self.scenario}", value="scenario"),
                questionary.Choice(f"Model        {current_model}", value="model"),
                questionary.Choice(
                    f"Tool output  {'expanded' if self.expand_tools else 'compact'}",
                    value="verbose",
                ),
                questionary.Choice(
                    f"Thinking     {'visible' if self.show_thinking else 'hidden'}",
                    value="thinking",
                ),
            ]
            if self.connection is not None:
                allowed = self.connection.profile.allowed_models
                allowed_label = ", ".join(allowed) if allowed else "all (from API)"
                choices.extend(
                    [
                        questionary.Choice(
                            f"Schema mode     {self.connection.profile.schema_mode}",
                            value="schema",
                        ),
                        questionary.Choice(
                            f"Allowed models  {allowed_label}",
                            value="allowed_models",
                        ),
                        questionary.Choice(
                            f"Timeout (s)     {self.connection.profile.timeout_seconds:g}",
                            value="timeout",
                        ),
                        questionary.Choice(
                            f"Max tokens      {self.connection.profile.max_output_tokens}",
                            value="tokens",
                        ),
                    ]
                )
            choices.append(questionary.Choice("Back", value="back"))
            selected = questionary.select("Settings", choices=choices).unsafe_ask()
            if selected is None or selected == "back":
                return
            if selected in {"verbose", "thinking"}:
                self.dispatch(f"/{selected}", "toggle")
                continue
            if selected == "schema":
                connection = self.settings()
                mode = choose("Structured plan output", ("prompt", "native"), "")
                if mode is not None and mode != connection.profile.schema_mode:
                    schema_mode: Literal["prompt", "native"] = (
                        "native" if mode == "native" else "prompt"
                    )
                    updated = connection.model_copy(
                        update={
                            "profile": connection.profile.model_copy(
                                update={"schema_mode": schema_mode}
                            )
                        }
                    )
                    self.connection = updated
                    if self.on_profile_update is not None:
                        self.on_profile_update(updated)
                    typer.echo(f"Schema mode set to {mode}.")
                continue
            if selected == "allowed_models":
                connection = self.settings()
                entered = questionary.text(
                    "Allowed models (comma-separated, blank for all from API)",
                    default=", ".join(connection.profile.allowed_models),
                ).unsafe_ask()
                if entered is not None:
                    parsed = tuple(
                        dict.fromkeys(
                            part.strip() for part in entered.split(",") if part.strip()
                        )
                    )
                    updated = connection.model_copy(
                        update={
                            "profile": connection.profile.model_copy(
                                update={"allowed_models": parsed}
                            )
                        }
                    )
                    self.connection = updated
                    if self.on_profile_update is not None:
                        self.on_profile_update(updated)
                    typer.echo(
                        f"Allowed models: {', '.join(parsed) if parsed else 'all (from API)'}."
                    )
                continue
            if selected == "timeout":
                connection = self.settings()
                entered = questionary.text(
                    "Request timeout (seconds)",
                    default=f"{connection.profile.timeout_seconds:g}",
                ).unsafe_ask()
                if entered is not None and entered.strip():
                    seconds = float(entered.strip())
                    if seconds <= 0:
                        raise ValueError("Timeout must be positive.")
                    updated = connection.model_copy(
                        update={
                            "profile": connection.profile.model_copy(
                                update={"timeout_seconds": seconds}
                            )
                        }
                    )
                    self.connection = updated
                    if self.on_profile_update is not None:
                        self.on_profile_update(updated)
                    typer.echo(f"Timeout set to {seconds:g}s.")
                continue
            if selected == "tokens":
                connection = self.settings()
                entered = questionary.text(
                    "Max output tokens",
                    default=str(connection.profile.max_output_tokens),
                ).unsafe_ask()
                if entered is not None and entered.strip():
                    limit = int(entered.strip())
                    if limit <= 0:
                        raise ValueError("Max output tokens must be positive.")
                    updated = connection.model_copy(
                        update={
                            "profile": connection.profile.model_copy(
                                update={"max_output_tokens": limit}
                            )
                        }
                    )
                    self.connection = updated
                    if self.on_profile_update is not None:
                        self.on_profile_update(updated)
                    typer.echo(f"Max output tokens set to {limit}.")
                continue
            self.dispatch(f"/{selected}", "")

    def _select_model(self, argument: str) -> None:
        connection = self.settings()
        selected_model: str | None = None
        if argument.strip():
            selected_model = argument.strip()
        else:
            models: list[str] = []
            if self.list_models is not None:
                try:
                    models = self.list_models(connection)
                except (ModelError, NotImplementedError, OSError, ValueError):
                    models = []
            if models:
                if can_use_tui_picker():
                    picked = pick_model_searchable(
                        models, connection.profile.model, MANUAL_MODEL_CHOICE
                    )
                else:
                    picked = questionary.select(
                        "Model",
                        choices=[*models, MANUAL_MODEL_CHOICE],
                    ).unsafe_ask()
                if picked is None:
                    return
                if picked != MANUAL_MODEL_CHOICE:
                    selected_model = str(picked)
            if selected_model is None:
                entered = questionary.text(
                    "Model ID", default=connection.profile.model
                ).unsafe_ask()
                selected_model = str(entered) if entered is not None else None
        if selected_model and selected_model.strip():
            model_id = selected_model.strip()
            updated = connection.model_copy(
                update={
                    "profile": connection.profile.model_copy(update={"model": model_id})
                }
            )
            self.connection = updated
            if self.on_profile_update is not None:
                self.on_profile_update(updated)
            typer.echo(f"Model set to {model_id}.")

    def benchmark(self, argument: str) -> None:
        selected = self.settings()
        profile = choose("Benchmark profile", tuple(PROFILES), argument)
        if profile is None:
            return
        scenarios, repetitions = PROFILES[profile]
        runs = len(scenarios) * repetitions * 6
        if not questionary.confirm(
            f"Run {runs} benchmark cases with {selected.profile.model}?", default=False
        ).unsafe_ask():
            return
        pilot = None
        if profile != "smoke":
            pilot = questionary.text("Live smoke pilot ID").unsafe_ask()
            if not pilot or not pilot.strip():
                return
            pilot = pilot.strip()
        self.run_benchmark(profile, selected, None, pilot)

    def settings(self) -> LLMConfig:
        if self.connection is None:
            raise ValueError("No model connected. Use /login or /profile first.")
        return self.connection

    def toolbar(self) -> FormattedText:
        width = max(40, shutil.get_terminal_size((100, 24)).columns)
        left1 = f" {Path.cwd().name} · {self.runtime}/{self.pattern} · {self.scenario}"
        right1 = (
            f"tools:{'expanded' if self.expand_tools else 'compact'} · "
            f"think:{'on' if self.show_thinking else 'off'} "
        )
        line1 = _pad_two_sides(left1, right1, width) + "\n"
        if self.input_tokens or self.output_tokens:
            left2 = (
                f" ↑{format_tokens(self.input_tokens)} "
                f"↓{format_tokens(self.output_tokens)}"
            )
        else:
            left2 = " /help · Ctrl+L model · Ctrl+O tools · Ctrl+T thinking"
        if self.connection is not None:
            right2 = (
                f"{self.connection.profile.model} ({self.connection.profile_name}) "
            )
        else:
            right2 = "no-model · /login "
        line2 = _pad_two_sides(left2, right2, width)
        return FormattedText([("class:toolbar", line1), ("class:toolbar", line2)])

    def status_line(self) -> str:
        model = self.connection.profile.model if self.connection else "No model"
        base = f" {Path.cwd().name} | {model} | {self.runtime}/{self.pattern} | {self.scenario} "
        if self.input_tokens or self.output_tokens:
            return (
                f"{base}| ↑{format_tokens(self.input_tokens)} "
                f"↓{format_tokens(self.output_tokens)} "
            )
        return base

    @staticmethod
    def pick_scenario(argument: str) -> str | None:
        if argument:
            return choose("Scenario", SCENARIOS, argument.upper())
        choices = [
            questionary.Choice(
                f"{identifier} - {load_scenario(identifier).inputs.description}",
                value=identifier,
            )
            for identifier in SCENARIOS
        ]
        selected = questionary.select("Scenario", choices=choices).unsafe_ask()
        return str(selected) if selected is not None else None


def choose(label: str, choices: tuple[str, ...], argument: str) -> str | None:
    if argument:
        if argument not in choices:
            raise ValueError(f"{label} must be one of: {', '.join(choices)}.")
        return argument
    selected = questionary.select(label, choices=list(choices)).unsafe_ask()
    return str(selected) if selected is not None else None
