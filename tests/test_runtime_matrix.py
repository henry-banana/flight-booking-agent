import pytest

from flight_agent.application.composition import VARIANTS, open_run
from flight_agent.configuration.models import FakeConfig
from flight_agent.domain.contracts import HumanResponse, RunStatus
from flight_agent.environment.scenarios import load_scenario
from flight_agent.evaluation.evaluator import Verdict, evaluate
from flight_agent.evaluation.runner import response_for
from flight_agent.harness.limits import ExecutionLimits
from flight_agent.llm.contracts import Message, ModelReply, ToolCall
from flight_agent.llm.scripted import ScriptedModel


@pytest.mark.parametrize("variant", VARIANTS, ids=str)
@pytest.mark.parametrize(
    "case_id", ["B01", "B03", "B05", "B09", "B10", "B11", "B12", "B20"]
)
def test_shared_runtime_contract(variant, case_id):
    case = load_scenario(case_id)
    session = open_run(variant, case.inputs, FakeConfig())
    result = session.start(case.inputs.request_draft)
    if case.human_script:
        assert result.status == RunStatus.AWAITING_APPROVAL
        before = session.evidence()
        assert not before.snapshot.payments
        handoff = result.handoff
        assert handoff
        with pytest.raises(ValueError):
            session.resume(
                response_for(handoff, {"approved": True}).model_copy(
                    update={"handoff_id": "wrong"}
                )
            )
        response = response_for(handoff, case.human_script[0])
        result = session.resume(response)
        with pytest.raises(ValueError):
            session.resume(response)
    evidence = session.evidence()
    evaluation = evaluate(case.oracle, result, evidence)
    assert evaluation.verdict == Verdict.PASS, (result, evidence.trace)
    if variant.runtime == "framework" and case_id != "B12":
        assert any(event.event == "graph_node" for event in evidence.trace)
    if case_id == "B11":
        assert sum(event.kind == "pay" for event in evidence.ledger) == 1
        assert any(event.event == "reconciled" for event in evidence.trace)


@pytest.mark.parametrize(
    "variant", [v for v in VARIANTS if v.pattern == "react"], ids=str
)
def test_react_rejects_whole_batch_and_false_claims(variant):
    case = load_scenario("B01")
    model = ScriptedModel(
        [
            ModelReply(
                message=Message(
                    role="assistant",
                    tool_calls=(
                        ToolCall(
                            call_id="first",
                            name="book_seat",
                            arguments={"flight_id": "A1", "expected_fare_version": 1},
                        ),
                        ToolCall(
                            call_id="second",
                            name="pay",
                            arguments={"booking_id": "fake", "expected_amount_vnd": 1},
                        ),
                    ),
                )
            ),
            ModelReply(message=Message(role="assistant", content="Paid!")),
            ModelReply(message=Message(role="assistant", content="Paid!")),
        ]
    )
    session = open_run(variant, case.inputs, FakeConfig(), model=model)
    result = session.start(case.inputs.request_draft)
    assert result.status == RunStatus.UNRECOVERABLE_ERROR
    assert not result.verified_success
    assert not session.evidence().ledger
    assert {
        item.data["call_id"]
        for item in session.evidence().trace
        if item.event == "tool_rejected"
    } == {"first", "second"}


def test_model_limit_and_clarification():
    case = load_scenario("B12")
    run = open_run(
        VARIANTS[0], case.inputs, FakeConfig(), ExecutionLimits(model_calls=1)
    )
    outcome = run.start(case.inputs.request_draft)
    assert outcome.handoff
    first = HumanResponse(
        handoff_id=outcome.handoff.handoff_id,
        request_id=outcome.handoff.request_id,
        kind="clarification",
        payload={"departure_date": "2026-12-20"},
    )
    assert run.resume(first).status == RunStatus.BUDGET_EXHAUSTED
    assert run.evidence().counters["model_calls"] == 1
