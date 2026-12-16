from flight_agent.domain.contracts import HumanResponse, RunResult, RunStatus
from flight_agent.domain.models import BookingRequest
from flight_agent.domain.planning import PlanStep
from flight_agent.domain.tool_contracts import ToolCode, ToolResult
from flight_agent.harness.core import Harness
from flight_agent.llm.contracts import Message, ModelError, ModelPort

from ..messages import get_plan, initial_messages
from ..plan_data import PlanData


class ScratchPlanExecute:
    def __init__(self, harness: Harness, model: ModelPort):
        self.harness = harness
        self.model = model
        self.history: list[Message] = []
        self.data: PlanData | None = None
        self.pending: PlanStep | None = None
        self.failed = False

    def start(self, request: BookingRequest) -> RunResult:
        self.harness.begin(request)
        self.history = initial_messages(request)
        return self._run()

    def resume(self, response: HumanResponse) -> RunResult:
        outcome = self.harness.resume(response)
        if isinstance(outcome, RunResult):
            return outcome
        _, result = outcome
        assert self.pending is not None
        self._accept(self.pending, result)
        self.pending = None
        return self._run()

    def _plan(self) -> PlanData | None:
        planned = get_plan(self.harness, self.model, self.history)
        return PlanData(planned) if planned else None

    def _accept(self, step: PlanStep, result: ToolResult) -> None:
        assert self.data is not None
        self.harness.trace.emit(
            "plan_step",
            planned_operation=step.operation,
            step_id=step.step_id,
            code=result.code.value,
            revision=self.data.revision,
        )
        self.failed = self.data.apply(step, result) == "failed"

    def _run(self) -> RunResult:
        while True:
            stopped = self.harness.terminal()
            if stopped:
                return stopped
            if self.failed:
                return self.harness.final(
                    RunStatus.PLAN_FAILED, "The selected plan cannot continue."
                )
            if self.data is None:
                try:
                    self.data = self._plan()
                except ModelError as exc:
                    return self.harness.model_failure(exc)
            if self.data is None or (step := self.data.eligible()) is None:
                return self.harness.final(
                    RunStatus.PLAN_FAILED, "No valid runnable plan remains."
                )
            try:
                action = self.data.call(step, self.harness)
            except ValueError:
                action = ToolResult(code=ToolCode.INVALID)
            result = (
                action
                if isinstance(action, ToolResult)
                else self.harness.dispatch(action)
            )
            if isinstance(result, RunResult):
                self.pending = step
                return result
            self._accept(step, result)
