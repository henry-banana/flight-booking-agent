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
from prompt_toolkit.history import InMemoryHistory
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

SCENARIOS = tuple(f"B{number:02d}" for number in range(1, 21))
MANUAL_MODEL_CHOICE = "Enter model ID manually..."

COMMANDS = {
    "/book": "Enter a structured flight booking request.",
    "/login": "Configure an endpoint, model and API key.",
    "/logout": "Disconnect the current session.",
    "/model": "Select a model ID for this session.",
    "/profile": "Select a saved connection.",
    "/test": "Test the current live connection on both adapters.",
    "/settings": "Choose runtime, pattern, scenario, model or schema mode.",
    "/runtime": "Switch runtime (scratch or framework).",
    "/pattern": "Switch agent pattern (react, plan-execute, hybrid).",
    "/scenario": "Choose the default scenario (B01-B20).",
    "/run": "Run the current scenario, or /run B11 to pick one.",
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
        ("/book", "/settings", "/runtime", "/pattern", "/scenario", "/run"),
    ),
    ("Benchmarks", ("/benchmark", "/resume")),
    ("Session", ("/session", "/help", "/quit")),
)

ALIASES = {"/config": "/login", "/status": "/session", "/exit": "/quit"}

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

_PROMPT_STYLE = Style.from_dict(
    {
        "bottom-toolbar": "noreverse #888888",
        "toolbar": "noinherit #888888",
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
    def get_completions(
        self, document: Document, complete_event: CompleteEvent
    ) -> Iterable[Completion]:
        text = document.text_before_cursor.lstrip()
        if text.startswith("/"):
            if " " not in text:
                prefix = text.lower()
                for cmd, desc in COMMANDS.items():
                    if cmd.startswith(prefix):
                        yield Completion(
                            cmd, start_position=-len(text), display_meta=desc
                        )
                return
            cmd, _, rest = text.partition(" ")
            resolved = ALIASES.get(cmd.lower(), cmd.lower())
            arg = rest.lstrip()
            start_pos = -len(arg)
            for value, meta in _argument_options(resolved):
                if value.lower().startswith(arg.lower()):
                    yield Completion(value, start_position=start_pos, display_meta=meta)
            return
        if text and " " not in text:
            upper = text.upper()
            for sid, desc in _scenario_descriptions().items():
                if sid.startswith(upper):
                    yield Completion(sid, start_position=-len(text), display_meta=desc)


def _argument_options(command: str) -> tuple[tuple[str, str], ...]:
    if command == "/runtime":
        return _RUNTIME_CHOICES
    if command == "/pattern":
        return _PATTERN_CHOICES
    if command in {"/scenario", "/run"}:
        return tuple(_scenario_descriptions().items())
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


def _read_prompt(
    session: PromptSession[str], bottom_toolbar: Callable[[], FormattedText]
) -> str:
    return session.prompt("> ", bottom_toolbar=bottom_toolbar)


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
    connection: LLMConfig | None = None
    list_models: Callable[[LLMConfig], list[str]] | None = None
    on_settings_change: Callable[[str, str, str], None] | None = None
    on_profile_update: Callable[[LLMConfig], None] | None = None
    run_request: Callable[[str, str, str, LLMConfig], None] | None = None
    run_book_form: Callable[[str, str, LLMConfig], None] | None = None
    initial_request: str | None = None
    input_reader: Callable[[], str | None] | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    _last_interrupt: float = 0.0

    def record_usage(self, input_tokens: int, output_tokens: int) -> None:
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens

    def _save_settings(self) -> None:
        if self.on_settings_change is not None:
            self.on_settings_change(self.runtime, self.pattern, self.scenario)

    def serve(self) -> None:
        typer.secho("flight-agent ", fg=typer.colors.CYAN, bold=True, nl=False)
        typer.secho(f"v{self.version}", dim=True)
        typer.secho(
            "/ commands · type a booking request or B01-B20 · Ctrl+C ×2 quit",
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
            prompt_session = PromptSession(
                history=InMemoryHistory(),
                completer=SlashCompleter(),
                complete_while_typing=True,
                reserve_space_for_menu=6,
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
            command in {"/help", "/session", "/test", "/logout", "/settings", "/book"}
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
                    "Tip: type a booking request directly, or a scenario ID like B01.",
                    dim=True,
                )
            case "/session":
                typer.echo(self.status_line())
            case "/book":
                if self.run_book_form is None:
                    raise ValueError("Interactive booking form is unavailable.")
                self.run_book_form(self.runtime, self.pattern, self.settings())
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
            ]
            if self.connection is not None:
                choices.append(
                    questionary.Choice(
                        f"Schema mode  {self.connection.profile.schema_mode}",
                        value="schema",
                    )
                )
            choices.append(questionary.Choice("Back", value="back"))
            selected = questionary.select("Settings", choices=choices).unsafe_ask()
            if selected is None or selected == "back":
                return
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
            self.connection = connection.model_copy(
                update={
                    "profile": connection.profile.model_copy(update={"model": model_id})
                }
            )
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
        line1 = (
            f" {Path.cwd().name}  ·  {self.runtime}/{self.pattern} · {self.scenario}\n"
        )
        if self.input_tokens or self.output_tokens:
            left = f" ↑{format_tokens(self.input_tokens)} ↓{format_tokens(self.output_tokens)}"
        else:
            left = " / commands · type a booking request or B01-B20"
        if self.connection is not None:
            right = (
                f"  |  {self.connection.profile.model} ({self.connection.profile_name})"
            )
        else:
            right = "  |  no-model · /login"
        return FormattedText(
            [("class:toolbar", line1), ("class:toolbar", left + right)]
        )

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
