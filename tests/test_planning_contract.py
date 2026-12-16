import pytest
from pydantic import SecretStr

from flight_agent.application.composition import VARIANTS, open_run
from flight_agent.configuration.models import FakeConfig, LLMConfig, Profile
from flight_agent.domain.contracts import RunStatus
from flight_agent.domain.planning import Plan, PlanStep
from flight_agent.environment.scenarios import FaultRule, load_scenario
from flight_agent.runtimes.messages import extract_json_payload


@pytest.mark.parametrize(
    "variant", [v for v in VARIANTS if v.pattern == "hybrid"], ids=str
)
def test_hybrid_preserves_existing_hold_during_replan(variant):
    case = load_scenario("B01")
    scenario = case.inputs.model_copy(
        update={"faults": (FaultRule(tool="pay", effect="PERMANENT_ERROR"),)}
    )
    session = open_run(variant, scenario, FakeConfig())
    result = session.start(scenario.request_draft)
    assert result.status == RunStatus.COMPLETED
    evidence = session.evidence()
    assert evidence.counters["replans"] == 1
    assert [event.kind for event in evidence.ledger].count("hold") == 1
    assert [event.kind for event in evidence.ledger].count("pay") == 1


def test_plan_rejects_forward_dependency():
    bad = PlanStep(
        step_id="a",
        operation="check_seat",
        arguments={"flight_id": "A1"},
        depends_on=("b",),
    )
    after = PlanStep(step_id="b", operation="check_seat", arguments={"flight_id": "A1"})
    with pytest.raises(ValueError, match="earlier"):
        Plan(plan_id="invalid", steps=(bad, after))


def test_extract_json_payload_variants():
    assert extract_json_payload('{"a": 1}') == '{"a": 1}'
    assert extract_json_payload('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert (
        extract_json_payload('<think>reasoning {ignored}</think>\n{"a": 1}')
        == '{"a": 1}'
    )
    assert extract_json_payload('Here is the plan:\n{"a": {"b": 2}}\nDone.') == (
        '{"a": {"b": 2}}'
    )


def test_open_run_uses_profile_timeout_when_limits_omitted():
    case = load_scenario("B01")
    config = LLMConfig(
        profile_name="fit",
        profile=Profile(
            provider_id="fit",
            base_url="https://gateway.invalid/v1",
            model="demo",
            timeout_seconds=90,
        ),
        key=SecretStr("sentinel"),
        source="session",
    )
    session = open_run(VARIANTS[0], case.inputs, config)
    try:
        assert session.budget.limits.request_timeout == 90
    finally:
        session.close()
