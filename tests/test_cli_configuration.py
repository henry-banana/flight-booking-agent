import io
import json
import re
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from pydantic import SecretStr
from rich.console import Console
from typer.testing import CliRunner

from flight_agent.application.intake import (
    build_live_catalog,
    extract_request,
    parse_vnd,
)
from flight_agent.cli import main as cli
from flight_agent.cli import shell as shell_mod
from flight_agent.cli.shell import MANUAL_MODEL_CHOICE, SlashCompleter, SlashSession
from flight_agent.cli.transcript import (
    BookingTranscript,
    render_approval,
    render_result,
)
from flight_agent.configuration.loader import config_path
from flight_agent.configuration.models import FakeConfig, LLMConfig, Profile
from flight_agent.configuration.storage import load_settings
from flight_agent.domain.contracts import Handoff, RunResult, RunStatus
from flight_agent.domain.models import PermissionPolicy, RequestDraft
from flight_agent.harness.core import Harness
from flight_agent.harness.limits import ExecutionLimits, RunBudget
from flight_agent.harness.trace import TraceEvent, TraceRecorder
from flight_agent.llm.contracts import Message, ModelReply
from flight_agent.runtimes.messages import get_plan


class Answer:
    def __init__(self, answer):
        self.answer = answer

    def unsafe_ask(self):
        return self.answer


@pytest.fixture
def cli_env(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("FLIGHT_LAB_TEST_KEY", "private-test-value")
    monkeypatch.setattr(cli, "_interactive", lambda: True)
    return CliRunner()


def provide_answers(monkeypatch, *, texts, selects, confirms, password=None):
    entries = iter(texts)
    choices = iter(selects)
    agreement = iter(confirms)
    monkeypatch.setattr(cli.questionary, "text", lambda *_, **__: Answer(next(entries)))
    monkeypatch.setattr(
        cli.questionary, "select", lambda *_, **__: Answer(next(choices))
    )
    monkeypatch.setattr(
        cli.questionary, "confirm", lambda *_, **__: Answer(next(agreement))
    )
    monkeypatch.setattr(cli.questionary, "password", lambda *_, **__: Answer(password))


def test_environment_profile_setup_edit_show_reset(cli_env, monkeypatch):
    values = [
        "test-provider",
        "https://gateway.invalid/v1",
        "model-a",
        "FLIGHT_LAB_TEST_KEY",
    ]
    provide_answers(
        monkeypatch,
        texts=values,
        selects=["environment variable"],
        confirms=[False, True],
    )
    setup = cli_env.invoke(cli.app, ["config", "setup", "--name", "demo"])
    assert setup.exit_code == 0, setup.exception
    visible = cli_env.invoke(cli.app, ["config", "show", "--profile", "demo"])
    assert visible.exit_code == 0
    assert json.loads(visible.output)["model"] == "model-a"
    assert "private-test-value" not in visible.output
    assert not (config_path() / "auth.json").exists()
    provide_answers(
        monkeypatch,
        texts=[values[0], values[1], "model-b", values[3]],
        selects=["native", "environment variable"],
        confirms=[False, True],
    )
    assert cli_env.invoke(cli.app, ["config", "edit", "--name", "demo"]).exit_code == 0
    assert (
        json.loads(cli_env.invoke(cli.app, ["config", "show"]).output)["model"]
        == "model-b"
    )
    assert (
        cli_env.invoke(
            cli.app, ["config", "reset", "--name", "demo", "--yes"]
        ).exit_code
        == 0
    )
    assert cli_env.invoke(cli.app, ["config", "show"]).exit_code == 2


@pytest.mark.parametrize(
    "source,confirmations,auth_expected",
    [
        ("session-only key", [False], False),
        ("save key locally", [False, False], False),
        ("save key locally", [False, True], True),
    ],
)
def test_hidden_login_requires_save_consent(
    cli_env, monkeypatch, source, confirmations, auth_expected
):
    provide_answers(
        monkeypatch,
        texts=["lab", "https://gateway.invalid/v1", "example"],
        selects=[source],
        confirms=confirmations,
        password="hidden-test-value",
    )
    setup = cli_env.invoke(cli.app, ["config", "setup"])
    assert setup.exit_code == 0, setup.exception
    assert "hidden-test-value" not in setup.output
    assert (config_path() / "auth.json").exists() == auth_expected


def test_live_receipt_and_model_listing_use_the_configured_adapter(
    cli_env, monkeypatch
):
    provide_answers(
        monkeypatch,
        texts=["course", "https://gateway.invalid/v1", "chosen", "FLIGHT_LAB_TEST_KEY"],
        selects=["environment variable"],
        confirms=[False, True],
    )
    assert cli_env.invoke(cli.app, ["config", "setup"]).exit_code == 0
    monkeypatch.setattr(
        cli,
        "check_compatibility",
        lambda config: {
            "config": config.public(),
            "native": {"tool_roundtrip": True, "structured_output": True},
            "framework": {"tool_roundtrip": True, "structured_output": True},
        },
    )
    check = cli_env.invoke(cli.app, ["config", "test"])
    assert check.exit_code == 0
    assert (config_path() / "compatibility.json").is_file()
    assert json.loads(check.output)["config"]["model"] == "chosen"
    from flight_agent.llm import native

    class FakeModels:
        client = SimpleNamespace(
            models=SimpleNamespace(
                list=lambda **_: SimpleNamespace(
                    data=[SimpleNamespace(id="chosen")],
                )
            )
        )

    monkeypatch.setattr(native, "OpenAICompatibleModel", lambda *_: FakeModels())
    listing = cli_env.invoke(cli.app, ["models", "list"])
    assert json.loads(listing.output) == ["chosen"]


def test_cli_run_and_invalid_variant(cli_env):
    assert cli_env.invoke(cli.app, ["run", "--runtime", "other"]).exit_code == 2
    completed = cli_env.invoke(
        cli.app,
        ["run", "--offline", "--non-interactive", "--scenario", "B01", "--json"],
    )
    assert completed.exit_code == 0, completed.exception
    assert json.loads(completed.output)["verified_success"]
    paused = cli_env.invoke(
        cli.app,
        ["run", "--offline", "--non-interactive", "--scenario", "B20", "--json"],
    )
    assert (
        paused.exit_code == 3
        and json.loads(paused.output)["status"] == "AWAITING_APPROVAL"
    )


def slash_input(monkeypatch, commands):
    queue = iter(commands)
    monkeypatch.setattr(shell_mod, "PromptSession", lambda **_: object())
    monkeypatch.setattr(shell_mod, "_read_prompt", lambda *_: next(queue))


def connection_for_test() -> LLMConfig:
    return LLMConfig(
        profile_name="course",
        profile=Profile(
            provider_id="course", base_url="https://gateway.invalid/v1", model="first"
        ),
        key=SecretStr("hidden-session-key"),
        source="session",
    )


def test_slash_session_runs_multiple_variants_and_keeps_selection(cli_env, monkeypatch):
    connection = connection_for_test()
    monkeypatch.setattr(cli, "_setup", lambda name, editing: connection)
    actual_open_run = cli.open_run

    def mock_provider(variant, inputs, model_settings, **kwargs):
        assert isinstance(model_settings, LLMConfig)
        return actual_open_run(variant, inputs, FakeConfig(), **kwargs)

    monkeypatch.setattr(cli, "open_run", mock_provider)
    slash_input(
        monkeypatch,
        [
            "/help",
            "/run",
            "/login",
            "B01",
            "/runtime framework",
            "/pattern hybrid",
            "/scenario B11",
            "/session",
            "/run",
            "/quit",
        ],
    )
    result = cli_env.invoke(cli.app, [])
    assert result.exit_code == 0, result.output
    assert "No model connected. Use /login or /profile first." in result.output
    assert "first | framework/hybrid | B11" in result.output
    assert "Verified paid booking B01" in result.output
    assert "Verified paid booking B11" in result.output
    assert "search_flights" in result.output


def test_slash_session_reuses_hidden_key_and_shares_benchmark_path(
    cli_env, monkeypatch
):
    connection = connection_for_test()
    actions = []
    monkeypatch.setattr(cli, "_setup", lambda name, editing: connection)
    monkeypatch.setattr(
        cli,
        "_run",
        lambda r, p, scenario, settings, *args, **kwargs: actions.append(
            ("run", settings)
        ),
    )
    monkeypatch.setattr(
        cli, "_test_connection", lambda settings: actions.append(("test", settings))
    )
    monkeypatch.setattr(
        cli,
        "_benchmark",
        lambda selected, **kwargs: actions.append(("benchmark", selected)),
    )
    provide_answers(monkeypatch, texts=[], selects=[], confirms=[False, True])
    slash_input(
        monkeypatch,
        [
            "/login course",
            "/test",
            "/model second",
            "B11",
            "/benchmark smoke",
            "/benchmark smoke",
            "/logout",
            "/run",
            "/quit",
        ],
    )
    result = cli_env.invoke(cli.app, [])
    assert result.exit_code == 0, result.output
    assert [name for name, _ in actions] == ["test", "run", "benchmark"]
    assert all(isinstance(settings, LLMConfig) for _, settings in actions)
    assert actions[0][1].profile.model == "first"
    assert actions[1][1].profile.model == "second"
    assert actions[2][1].key == connection.key
    assert "hidden-session-key" not in result.output


def test_primary_print_is_live_and_does_not_apply_scripted_approval(
    cli_env, monkeypatch
):
    connection = connection_for_test()
    actual_open_run = cli.open_run
    chosen = []

    def config(profile, offline):
        assert not offline
        return connection

    def mock_provider(variant, inputs, model_settings, **kwargs):
        assert isinstance(model_settings, LLMConfig)
        session = actual_open_run(variant, inputs, FakeConfig(), **kwargs)
        chosen.append(session)
        return session

    monkeypatch.setattr(cli, "_configured", config)
    monkeypatch.setattr(cli, "open_run", mock_provider)
    result = cli_env.invoke(cli.app, ["-p", "-s", "B09", "--json"])
    assert result.exit_code == 3, result.output
    assert json.loads(result.output)["status"] == "AWAITING_APPROVAL"
    assert not chosen[0].evidence().snapshot.payments


def test_print_offline_remains_explicit_for_verification(cli_env):
    result = cli_env.invoke(cli.app, ["-p", "--offline", "-s", "B11", "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["verified_success"]


def test_interactive_approval(cli_env, monkeypatch):
    provide_answers(monkeypatch, texts=[], selects=[False], confirms=[])
    denied = cli_env.invoke(
        cli.app, ["run", "--offline", "--scenario", "B09", "--json"]
    )
    assert denied.exit_code == 3
    assert '"status": "APPROVAL_DENIED"' in denied.output


def test_noninteractive_setup_and_bad_live_flags(cli_env, monkeypatch):
    monkeypatch.setattr(cli, "_interactive", lambda: False)
    assert cli_env.invoke(cli.app, ["config", "setup"]).exit_code == 2
    assert cli_env.invoke(cli.app, ["run", "--offline", "--live"]).exit_code == 2
    assert cli_env.invoke(cli.app, ["benchmark", "--offline", "--live"]).exit_code == 2
    assert (
        cli_env.invoke(
            cli.app, ["benchmark", "--offline", "--profile", "missing"]
        ).exit_code
        == 2
    )
    assert (
        cli_env.invoke(
            cli.app, ["benchmark", "--offline", "--input-usd-per-million", "1"]
        ).exit_code
        == 2
    )


def test_version_and_model_flag_overrides(cli_env, monkeypatch):
    short_ver = cli_env.invoke(cli.app, ["-v"])
    long_ver = cli_env.invoke(cli.app, ["--version"])
    assert short_ver.exit_code == 0
    assert long_ver.exit_code == 0
    assert "flight-agent " in short_ver.output
    assert short_ver.output == long_ver.output

    bad_offline = cli_env.invoke(cli.app, ["-p", "--offline", "--model", "foo"])
    assert bad_offline.exit_code == 2
    assert "Cannot combine --model with --offline." in bad_offline.output

    connection = connection_for_test()
    seen_models: list[str] = []
    actual_open_run = cli.open_run

    monkeypatch.setattr(cli, "_configured", lambda profile, offline: connection)

    def capture_run(variant, inputs, model_settings, **kwargs):
        assert isinstance(model_settings, LLMConfig)
        seen_models.append(model_settings.profile.model)
        return actual_open_run(variant, inputs, FakeConfig(), **kwargs)

    monkeypatch.setattr(cli, "open_run", capture_run)
    res = cli_env.invoke(cli.app, ["-p", "-m", "second", "-s", "B01", "--json"])
    assert res.exit_code == 0, res.output
    assert seen_models == ["second"]
    assert json.loads(res.output)["verified_success"]


def test_settings_loop_and_model_listing_fallback(cli_env, monkeypatch):
    connection = connection_for_test()
    monkeypatch.setattr(cli, "_setup", lambda name, editing: connection)
    monkeypatch.setattr(cli, "_list_models_safe", lambda selected: ["m-one", "m-two"])
    provide_answers(
        monkeypatch,
        texts=["manual-model"],
        selects=[
            "runtime",
            "framework",
            "pattern",
            "hybrid",
            "scenario",
            "B11",
            "back",
            "m-two",
            MANUAL_MODEL_CHOICE,
        ],
        confirms=[],
    )
    slash_input(
        monkeypatch,
        ["/login", "/settings", "/model", "/model", "/session", "/quit"],
    )
    result = cli_env.invoke(cli.app, [])
    assert result.exit_code == 0, result.output
    assert "Model set to m-two." in result.output
    assert "Model set to manual-model." in result.output
    assert "manual-model | framework/hybrid | B11" in result.output


def test_transcript_events_and_token_status_line():
    session = SlashSession(
        setup=lambda *_: None,
        run_booking=lambda *_: None,
        test_connection=lambda *_: None,
        run_benchmark=lambda *_: None,
        version="0.1.0",
        connection=connection_for_test(),
    )
    buffer = io.StringIO()
    test_console = Console(file=buffer, force_terminal=False, width=120)
    transcript = BookingTranscript(test_console, on_usage=session.record_usage)
    now = datetime.now(UTC)
    events = [
        TraceEvent(
            number=1,
            time=now,
            elapsed=0.1,
            event="model_call",
            data={"phase": "structured"},
        ),
        TraceEvent(
            number=2,
            time=now,
            elapsed=0.2,
            event="model_result",
            data={"usage": {"input_tokens": 1500, "output_tokens": 250}},
        ),
        TraceEvent(
            number=3,
            time=now,
            elapsed=0.3,
            event="plan",
            data={"revision": 0, "operations": ["search_flights", "book_seat", "pay"]},
        ),
        TraceEvent(
            number=4,
            time=now,
            elapsed=0.4,
            event="tool_dispatched",
            data={
                "call_id": "c1",
                "tool": "search_flights",
                "arguments": {"origin": "SGN", "destination": "HAN"},
            },
        ),
        TraceEvent(
            number=5,
            time=now,
            elapsed=0.5,
            event="tool_result",
            data={"call_id": "c1", "tool": "search_flights", "code": "OK"},
        ),
        TraceEvent(
            number=6,
            time=now,
            elapsed=0.6,
            event="tool_result",
            data={"call_id": "c2", "tool": "pay", "code": "PAYMENT_RESPONSE_LOST"},
        ),
        TraceEvent(
            number=7,
            time=now,
            elapsed=0.7,
            event="reconciled",
            data={"via": "canonical_read"},
        ),
        TraceEvent(
            number=8,
            time=now,
            elapsed=0.8,
            event="tool_rejected",
            data={"tool": "pay", "reason": "denied"},
        ),
        TraceEvent(
            number=9,
            time=now,
            elapsed=0.9,
            event="replan_requested",
            data={"revision": 1, "reason": "PRICE_CHANGED"},
        ),
        TraceEvent(
            number=10,
            time=now,
            elapsed=1.0,
            event="model_failure",
            data={"category": "timeout"},
        ),
        TraceEvent(
            number=11,
            time=now,
            elapsed=1.1,
            event="outcome",
            data={
                "status": "COMPLETED",
                "counts": {"model_calls": 2, "tool_attempts": 3},
            },
        ),
    ]
    for event in events:
        transcript.emit(event)
    render_result(
        test_console,
        RunResult(
            status=RunStatus.COMPLETED,
            booking_id="BK-1",
            verified_success=True,
            summary="Verified paid booking BK-1.",
        ),
        transcript,
    )
    rendered = buffer.getvalue()
    assert "plan rev 0  search_flights → book_seat → pay" in rendered
    assert "search_flights(origin=SGN, destination=HAN)  OK" in rendered
    assert "pay  PAYMENT_RESPONSE_LOST" in rendered
    assert "Payment status reconciled." in rendered
    assert "pay  denied" in rendered
    assert "Revising plan (rev 1: PRICE_CHANGED)." in rendered
    assert "model error  timeout" in rendered
    assert "[COMPLETED] Verified paid booking BK-1." in rendered
    assert "calls: 2 · tools: 3 · ↑1.5k ↓250" in rendered
    assert "↑1.5k ↓250" in session.status_line()


def test_render_approval_panel_shows_terms_without_secrets():
    buffer = io.StringIO()
    test_console = Console(file=buffer, force_terminal=False, width=100)
    handoff = Handoff(
        handoff_id="B09-H1",
        request_id="B09",
        kind="approval",
        reason="This payment requires approval",
        relevant_state={
            "booking_id": "BK-99",
            "flight_id": "VN123",
            "fare_snapshot": {
                "price_vnd": 1850000,
                "version": 2,
                "refundable": False,
            },
            "expires_at": "2026-12-20T10:00:00Z",
        },
        side_effects=("A simulated seat is held.",),
        attempted_actions=("search_flights", "book_seat"),
        question="Approve payment of 1,850,000 VND for VN123?",
    )
    render_approval(test_console, handoff)
    panel_text = buffer.getvalue()
    assert "Approval Required" in panel_text
    assert "BK-99" in panel_text
    assert "VN123" in panel_text
    assert "1,850,000 VND" in panel_text
    assert "v2" in panel_text
    assert "No" in panel_text
    assert "A simulated seat is held." in panel_text
    assert "hidden-session-key" not in panel_text


def test_user_settings_persist_across_sessions(cli_env, monkeypatch):
    provide_answers(
        monkeypatch,
        texts=[],
        selects=["framework", "hybrid", "B11"],
        confirms=[],
    )
    slash_input(monkeypatch, ["/runtime", "/pattern", "/scenario", "/quit"])
    first = cli_env.invoke(cli.app, [])
    assert first.exit_code == 0, first.output
    saved = load_settings(config_path())
    assert (saved.runtime, saved.pattern, saved.scenario) == (
        "framework",
        "hybrid",
        "B11",
    )

    slash_input(monkeypatch, ["/session", "/quit"])
    second = cli_env.invoke(cli.app, [])
    assert second.exit_code == 0, second.output
    assert "framework/hybrid | B11" in second.output


def test_slash_completer_and_ctrl_c_twice_to_exit():
    from prompt_toolkit.completion import CompleteEvent
    from prompt_toolkit.document import Document

    completer = SlashCompleter()
    event = CompleteEvent()

    cmd_items = [c.text for c in completer.get_completions(Document("/p"), event)]
    assert "/pattern" in cmd_items and "/profile" in cmd_items

    fuzzy_items = [c.text for c in completer.get_completions(Document("/mod"), event)]
    assert "/model" in fuzzy_items

    pattern_items = [
        c.text for c in completer.get_completions(Document("/pattern hy"), event)
    ]
    assert pattern_items == ["hybrid"]

    scenario_items = [
        c.text for c in completer.get_completions(Document("/run B01"), event)
    ]
    assert scenario_items == ["B01"]

    bench_items = [
        c.text for c in completer.get_completions(Document("/benchmark "), event)
    ]
    assert bench_items == ["smoke", "standard", "extended"]

    assert [c.text for c in completer.get_completions(Document("B1"), event)] == []
    assert [c.text for c in completer.get_completions(Document("Book"), event)] == []

    steps = iter(["interrupt", "/session", "interrupt", "interrupt"])

    def reader():
        item = next(steps)
        if item == "interrupt":
            raise KeyboardInterrupt
        return item

    session = SlashSession(
        setup=lambda *_: None,
        run_booking=lambda *_: None,
        test_connection=lambda *_: None,
        run_benchmark=lambda *_: None,
        version="0.1.0",
        input_reader=reader,
    )
    session.serve()
    assert next(steps, "done") == "done"


def test_intake_extraction_catalog_and_vnd_parsing():
    assert parse_vnd("2,000,000") == 2_000_000
    assert parse_vnd("2tr") == 2_000_000
    assert parse_vnd("1.8tr") == 1_800_000
    assert parse_vnd("1,8tr") == 1_800_000
    with pytest.raises(ValueError):
        parse_vnd("0")

    class FakeExtractModel:
        def invoke(self, messages, tools, *, schema=None, timeout=None):
            return ModelReply(
                message=Message(
                    role="assistant",
                    content=(
                        '```json\n{"origin": "SGN", "destination": "DAD", '
                        '"departure_date": "2026-12-20", "depart_before": "12:00:00", '
                        '"max_price_vnd": 2000000, "preferred_airline": "VN"}\n```'
                    ),
                )
            )

    draft = extract_request("Đặt vé SGN đi DAD 20/12 dưới 2tr", FakeExtractModel())
    assert draft.origin == "SGN"
    assert draft.destination == "DAD"
    assert draft.max_price_vnd == 2_000_000
    assert draft.policy.auto_pay_max_vnd is None
    assert draft.policy.allow_hold is True

    catalog = build_live_catalog(draft)
    assert len(catalog.flights) == 5
    assert catalog.request_draft == draft

    class BadModel:
        def invoke(self, messages, tools, *, schema=None, timeout=None):
            return ModelReply(message=Message(role="assistant", content="not json"))

    with pytest.raises(ValueError, match="schema"):
        extract_request("invalid", BadModel())


def test_freeform_request_interactive_and_print_confirmation_gate(cli_env, monkeypatch):
    connection = connection_for_test()
    draft = RequestDraft(
        request_id="REQ-TEST1",
        passenger_id="USER",
        origin="SGN",
        destination="DAD",
        departure_date=datetime(2026, 12, 20, tzinfo=UTC).date(),
        max_price_vnd=2_000_000,
        policy=PermissionPolicy(
            allow_hold=True,
            allow_cancel_hold=True,
            auto_pay_max_vnd=None,
            require_nonrefundable_approval=True,
        ),
    )
    monkeypatch.setattr(cli, "_configured", lambda profile, offline: connection)
    monkeypatch.setattr(cli, "_extract_request_with_spinner", lambda text, cfg: draft)

    actual_open_run = cli.open_run
    calls: list[str] = []

    def fake_open_run(variant, inputs, model_settings, **kwargs):
        calls.append(inputs.id)
        return actual_open_run(variant, inputs, FakeConfig(), **kwargs)

    monkeypatch.setattr(cli, "open_run", fake_open_run)

    unconfirmed = cli_env.invoke(cli.app, ["-p", "-r", "Book SGN to DAD", "--json"])
    assert unconfirmed.exit_code == 3, unconfirmed.output
    assert json.loads(unconfirmed.output)["status"] == "AWAITING_CONFIRMATION"
    assert calls == []

    confirmed = cli_env.invoke(
        cli.app, ["-p", "-r", "Book SGN to DAD", "--yes", "--json"]
    )
    assert confirmed.exit_code == 3, confirmed.output
    assert json.loads(confirmed.output)["status"] == "AWAITING_APPROVAL"
    assert calls == ["REQ-TEST1"]

    provide_answers(
        monkeypatch,
        texts=[],
        selects=["Confirm and run", False],
        confirms=[],
    )
    slash_input(monkeypatch, ["Đặt vé SGN đi DAD", "/quit"])
    monkeypatch.setattr(
        cli, "load_profiles", lambda *_: SimpleNamespace(default_profile="course")
    )
    interactive = cli_env.invoke(cli.app, [])
    assert interactive.exit_code == 0, interactive.output
    assert "Confirm Booking Request" in interactive.output
    assert "APPROVAL_DENIED" in interactive.output


def test_root_list_models_flag_and_hidden_dev_flags(cli_env, monkeypatch):
    help_res = cli_env.invoke(
        cli.app, ["--help"], env={"NO_COLOR": "1", "TERM": "dumb"}
    )
    assert help_res.exit_code == 0
    plain_help = re.sub(r"\x1b\[[0-9;]*m", "", help_res.output)
    assert "--offline" not in plain_help
    assert "--live" not in plain_help
    assert "--request" in plain_help
    assert "--list-models" in plain_help

    connection = connection_for_test()
    monkeypatch.setattr(cli, "_configured", lambda profile, offline: connection)
    monkeypatch.setattr(cli, "_list_models", lambda selected: ["m-alpha", "m-beta"])
    listed = cli_env.invoke(cli.app, ["--list-models"])
    assert listed.exit_code == 0, listed.output
    assert json.loads(listed.output) == ["m-alpha", "m-beta"]


def test_plan_invalid_diagnostics_and_clarification_retry(monkeypatch):
    from flight_agent.environment.scenarios import load_scenario
    from flight_agent.environment.store import MockEnvironment

    case = load_scenario("B01")
    env = MockEnvironment.from_scenario(case.inputs)
    trace = TraceRecorder()
    harness = Harness(env, RunBudget(ExecutionLimits()), trace)

    class RepairingModel:
        def __init__(self):
            self.calls = 0

        def invoke(self, messages, tools, *, schema=None, timeout=None):
            self.calls += 1
            if self.calls == 1:
                return ModelReply(
                    message=Message(role="assistant", content='{"bad": 1}')
                )
            return ModelReply(
                message=Message(
                    role="assistant",
                    content=json.dumps(
                        {
                            "plan_id": "P1",
                            "steps": [
                                {
                                    "step_id": "s1",
                                    "operation": "search_flights",
                                    "arguments": {
                                        "origin": "SGN",
                                        "destination": "DAD",
                                        "departure_date": "2026-12-20",
                                    },
                                }
                            ],
                        }
                    ),
                )
            )

    plan = get_plan(harness, RepairingModel(), [Message(role="user", content="plan")])
    assert plan is not None
    invalid_events = [e for e in trace.events() if e.event == "plan_invalid"]
    assert len(invalid_events) == 1
    assert invalid_events[0].data["attempt"] == 1
    assert invalid_events[0].data["reason"]

    buffer = io.StringIO()
    transcript = BookingTranscript(
        Console(file=buffer, force_terminal=False, width=120)
    )
    transcript.emit(invalid_events[0])
    assert "! plan invalid (attempt 1):" in buffer.getvalue()

    answers = iter(["not-a-price", "2tr"])
    monkeypatch.setattr(cli, "_prompt", lambda *_, **__: next(answers))
    assert cli._prompt_clarification_field("max_price_vnd") == 2_000_000


def test_transcript_thinking_tool_previews_retry_and_trace_details():
    from flight_agent.cli.transcript import render_trace_details

    buffer = io.StringIO()
    test_console = Console(file=buffer, force_terminal=False, width=120)
    transcript = BookingTranscript(test_console, expand_tools=False, show_thinking=True)
    now = datetime.now(UTC)
    flights = [
        {
            "flight_id": f"VN10{i}",
            "airline": "VN",
            "origin": "SGN",
            "destination": "DAD",
            "departure_date": "2026-12-20",
            "departure_time": "08:00:00",
            "fare": {"price_vnd": 1_500_000 + i * 100_000, "refundable": True},
            "seats": 4,
        }
        for i in range(4)
    ]
    events = [
        TraceEvent(
            number=1,
            time=now,
            elapsed=0.1,
            event="model_retry",
            data={
                "attempt": 1,
                "max_retries": 2,
                "delay": 1.2,
                "category": "rate_limit",
            },
        ),
        TraceEvent(
            number=2,
            time=now,
            elapsed=0.2,
            event="model_result",
            data={
                "reasoning": "Line 1\nLine 2\nLine 3\nLine 4",
                "assistant_text": "Checking flights now.",
                "usage": {"input_tokens": 100, "output_tokens": 20},
            },
        ),
        TraceEvent(
            number=3,
            time=now,
            elapsed=0.3,
            event="tool_result",
            data={
                "call_id": "c1",
                "tool": "search_flights",
                "code": "OK",
                "data": {"flights": flights},
            },
        ),
    ]
    for ev in events:
        transcript.emit(ev)
    compact = buffer.getvalue()
    assert "thinking:" in compact
    assert "more thinking lines" in compact
    assert "Checking flights now." in compact
    assert "VN100 (VN)" in compact
    assert "+1 more flights" in compact

    hidden_buf = io.StringIO()
    hidden_transcript = BookingTranscript(
        Console(file=hidden_buf, force_terminal=False, width=120),
        expand_tools=True,
        show_thinking=False,
    )
    for ev in events[1:]:
        hidden_transcript.emit(ev)
    expanded_out = hidden_buf.getvalue()
    assert "thinking (hidden · Ctrl+T to show)" in expanded_out
    assert "VN103 (VN)" in expanded_out

    trace_buf = io.StringIO()
    render_trace_details(
        Console(file=trace_buf, force_terminal=False, width=120),
        transcript.events,
    )
    trace_out = trace_buf.getvalue()
    assert "Detailed Trace (3 events)" in trace_out
    assert "Line 4" in trace_out
    assert "VN103 (VN)" in trace_out


def test_compatibility_probe_parses_fenced_and_thinking_json():
    from flight_agent.llm.compatibility import probe

    class FencedProbeModel:
        def __init__(self):
            self.calls = 0

        def invoke(self, messages, tools, *, schema=None, timeout=None):
            self.calls += 1
            if self.calls == 1:
                from flight_agent.llm.contracts import ToolCall

                return ModelReply(
                    message=Message(
                        role="assistant",
                        tool_calls=(
                            ToolCall(
                                call_id="c1",
                                name="probe_echo",
                                arguments={"value": "roundtrip"},
                            ),
                        ),
                    )
                )
            return ModelReply(
                message=Message(
                    role="assistant",
                    content='<think>checking</think>\n```json\n{"ok": true}\n```',
                )
            )

    res = probe(FencedProbeModel())
    assert res["tool_roundtrip"] is True
    assert res["structured_output"] is True


def test_flights_profile_persistence_display_flags_and_fuzzy_match(
    cli_env, monkeypatch
):
    from flight_agent.cli.widgets import fuzzy_match
    from flight_agent.configuration.loader import load_profiles

    ok, score = fuzzy_match("3.5fl", "models/gemini-3.5-flash-lite")
    assert ok and score >= 0

    provide_answers(
        monkeypatch,
        texts=["p1", "https://gateway.invalid/v1", "m1", "FLIGHT_LAB_TEST_KEY"],
        selects=["environment variable"],
        confirms=[False, True],
    )
    assert (
        cli_env.invoke(cli.app, ["config", "setup", "--name", "alpha"]).exit_code == 0
    )

    provide_answers(
        monkeypatch,
        texts=["p2", "https://gateway.invalid/v2", "m2", "FLIGHT_LAB_TEST_KEY"],
        selects=["environment variable"],
        confirms=[False, True],
    )
    assert cli_env.invoke(cli.app, ["config", "setup", "--name", "beta"]).exit_code == 0

    slash_input(
        monkeypatch,
        [
            "/flights B01",
            "/profile alpha",
            "/verbose on",
            "/thinking off",
            "/quit",
        ],
    )
    res = cli_env.invoke(cli.app, [])
    assert res.exit_code == 0, res.output
    assert "Simulated Aviation Reference" in res.output
    assert "Scenario B01:" in res.output
    assert "Switched to profile alpha (m1)." in res.output
    assert load_profiles(config_path()).default_profile == "alpha"
    settings = load_settings(config_path())
    assert settings.expand_tools is True
    assert settings.show_thinking is False


def test_benchmark_runner_reports_progress_callback(tmp_path):
    from flight_agent.evaluation.manifest import build_manifest
    from flight_agent.evaluation.runner import BenchmarkRunner

    seen: list[tuple[int, int, str, str]] = []
    manifest = build_manifest(
        "smoke",
        {},
        offline=True,
        scenarios=("B01",),
        variants=("scratch/react",),
        repetitions=1,
    )
    runner = BenchmarkRunner(tmp_path)
    summary = runner.run(
        manifest,
        FakeConfig(),
        on_progress=lambda i, total, key, label: seen.append(
            (i, total, key.slug(), label)
        ),
    )
    assert summary["PASS"] == 1
    assert seen == [(1, 1, "B01-01-scratch-react", "PASS")]


def test_allowed_models_filters_model_listing_and_settings(cli_env, monkeypatch):
    from flight_agent.configuration.loader import load_profiles
    from flight_agent.configuration.models import Connection, CredentialReference
    from flight_agent.configuration.storage import save_profile

    binding = Connection(
        provider_id="gemini-aistudio",
        base_url="https://gateway.invalid/v1",
    )
    prof = Profile(
        **binding.model_dump(),
        model="gemini-3.5-flash-lite",
        allowed_models=("gemini-3.5-flash-lite",),
        credential=CredentialReference(
            source="env", name="FLIGHT_LAB_TEST_KEY", binding=binding
        ),
    )
    save_profile(config_path(), "gemini", prof)

    from flight_agent.llm import native

    def forbid_remote(*_args, **_kwargs):
        raise AssertionError("Should not query remote API when allowed_models is set")

    monkeypatch.setattr(native, "OpenAICompatibleModel", forbid_remote)

    listed = cli_env.invoke(cli.app, ["--list-models"])
    assert listed.exit_code == 0, listed.output
    assert json.loads(listed.output) == ["gemini-3.5-flash-lite"]

    provide_answers(
        monkeypatch,
        texts=["gemini-3.5-flash-lite, gemini-2.5-flash-lite"],
        selects=["allowed_models", "back"],
        confirms=[],
    )
    slash_input(monkeypatch, ["/settings", "/quit"])
    res = cli_env.invoke(cli.app, [])
    assert res.exit_code == 0, res.output
    assert "Allowed models: gemini-3.5-flash-lite, gemini-2.5-flash-lite." in res.output
    reloaded = load_profiles(config_path()).profiles["gemini"]
    assert reloaded.allowed_models == (
        "gemini-3.5-flash-lite",
        "gemini-2.5-flash-lite",
    )
