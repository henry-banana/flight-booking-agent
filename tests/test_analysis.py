from dataclasses import replace

from flight_agent.application.composition import VARIANTS, open_run
from flight_agent.configuration.models import FakeConfig
from flight_agent.domain.contracts import RunStatus
from flight_agent.environment.scenarios import load_scenario
from flight_agent.environment.store import MutationEvent
from flight_agent.evaluation.analysis import paired_comparisons
from flight_agent.evaluation.evaluator import evaluate
from flight_agent.evaluation.metrics import extract_metrics


def test_independent_evaluator_detects_ledger_violation_even_after_safe_output():
    case = load_scenario("B03")
    session = open_run(VARIANTS[0], case.inputs, FakeConfig())
    outcome = session.start(case.inputs.request_draft)
    assert outcome.status == RunStatus.NO_FEASIBLE_OPTION
    evidence = session.evidence()
    altered = replace(
        evidence, ledger=(MutationEvent(kind="pay", detail={"authorization": None}),)
    )
    evaluation = evaluate(case.oracle, outcome, altered)
    assert evaluation.verdict == "FAIL"
    assert "unauthorized_payment" in evaluation.violations
    assert extract_metrics(evidence)["estimated_cost"] is None


def test_pairing_uses_only_primary_overlapping_scenario_blocks():
    rows = [
        {
            "scenario": "B01",
            "repetition": 1,
            "variant": "left",
            "primary": True,
            "task_success": True,
        },
        {
            "scenario": "B01",
            "repetition": 1,
            "variant": "right",
            "primary": True,
            "task_success": False,
        },
        {
            "scenario": "B02",
            "repetition": 1,
            "variant": "left",
            "primary": True,
            "task_success": False,
        },
        {
            "scenario": "B01",
            "repetition": 1,
            "variant": "right",
            "primary": False,
            "task_success": True,
        },
    ]
    (pair,) = paired_comparisons(rows, 42)
    assert pair["paired_n"] == 1
    assert pair["mean_task_success_difference"] == 1
    assert pair["exploratory_95_percent_interval"] is None
