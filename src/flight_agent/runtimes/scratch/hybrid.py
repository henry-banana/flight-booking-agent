from typing import Any

from flight_agent.domain.contracts import RunResult, RunStatus
from flight_agent.domain.planning import PlanStep
from flight_agent.domain.tool_contracts import ToolResult
from flight_agent.llm.contracts import Message, ModelError

from ..hybrid_policy import MATERIAL_CODES, review
from ..messages import get_plan
from ..plan_data import PlanData
from .plan_execute import ScratchPlanExecute


class ScratchHybrid(ScratchPlanExecute):
    def __init__(self, harness, model):
        super().__init__(harness, model)
        self._revision = 0
        self._last_review = 0
        self._needs_replan = False
        self._preserved: dict[str, tuple[str, dict[str, Any]]] = {}

    def _plan(self) -> PlanData | None:
        plan = get_plan(
            self.harness,
            self.model,
            self.history,
            revision=self._revision,
            preserved=self._preserved,
        )
        if plan is None:
            return None
        return PlanData(
            plan,
            revision=self._revision,
            outputs={step: self._preserved[step][1] for step in plan.preserved_steps},
        )

    def _accept(self, step: PlanStep, result: ToolResult) -> None:
        super()._accept(step, result)
        event = self.harness.trace.events()[-1]
        self.history.append(
            Message(
                role="user",
                content=(
                    f"Observed step {step.operation}, event {event.number}: {result.model_dump_json()}"
                ),
            )
        )
        self._needs_replan = self.failed and result.code in MATERIAL_CODES
        count = self.harness.budget.counts["tool_dispatches"]
        if (
            not self.failed
            and count - self._last_review >= 2
            and self.harness.terminal() is None
        ):
            self._last_review = count
            self._needs_replan = review(
                self.harness, self.model, self.history, event.number, result
            )
        if self._needs_replan and self._revision < self.harness.budget.limits.replans:
            self._revision += 1
            self.harness.budget.counts["replans"] += 1
            self.harness.trace.emit(
                "replan_requested",
                evidence_event=event.number,
                revision=self._revision,
                reason=result.code.value,
            )
            if self.data is not None:
                self._preserved = self.data.preservable(self.harness)
            self.data = None
            self.failed = False

    def _run(self) -> RunResult:
        try:
            return super()._run()
        except ModelError as exc:
            return self.harness.model_failure(exc)

    def resume(self, response) -> RunResult:
        try:
            return super().resume(response)
        except ModelError as exc:
            return self.harness.final(
                RunStatus.UNRECOVERABLE_ERROR, f"Review stopped ({exc.category})."
            )
