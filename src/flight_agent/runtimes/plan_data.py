from dataclasses import dataclass, field
from typing import Any

from flight_agent.domain.models import BookingStatus
from flight_agent.domain.planning import (
    Plan,
    PlanStep,
    bind_arguments,
    select_candidate,
)
from flight_agent.domain.tool_contracts import ToolCode, ToolResult
from flight_agent.harness.core import Harness
from flight_agent.llm.contracts import ToolCall


@dataclass
class PlanData:
    plan: Plan
    revision: int = 0
    index: int = 0
    attempts: int = 0
    outputs: dict[str, dict[str, Any]] = field(default_factory=dict)
    tried: set[str] = field(default_factory=set)
    branch: str | None = None
    entered: set[str] = field(default_factory=set)

    def preservable(self, harness: Harness) -> dict[str, tuple[str, dict[str, Any]]]:
        snapshot = harness.environment.snapshot()
        assert harness.request is not None
        operations = {
            **self.plan.preserved_steps,
            **{step.step_id: step.operation for step in self.plan.steps},
        }
        valid = {}
        for step_id, operation in operations.items():
            output = self.outputs.get(step_id)
            if operation != "book_seat" or not output:
                continue
            booking = snapshot.owned_booking(
                harness.request, output["booking"]["booking_id"]
            )
            if (
                booking
                and booking.status == BookingStatus.HELD
                and booking.expires_at > snapshot.now
            ):
                valid[step_id] = (
                    operation,
                    {"booking": booking.model_dump(mode="json")},
                )
        return valid

    def eligible(self) -> PlanStep | None:
        branch_targets = {
            target for step in self.plan.steps for target in step.on_error.values()
        }
        while self.index < len(self.plan.steps):
            step = self.plan.steps[self.index]
            if self.branch is not None and step.step_id != self.branch:
                self.index += 1
                continue
            if not set(step.depends_on) <= self.outputs.keys() or (
                self.branch is None
                and step.step_id in branch_targets
                and step.step_id not in self.entered
            ):
                self.index += 1
                continue
            self.branch = None
            self.entered.add(step.step_id)
            return step
        return None

    def apply(self, step: PlanStep, result: ToolResult) -> str:
        if result.code == ToolCode.OK:
            self.outputs[step.step_id] = result.data
            self.attempts = 0
            self.index += 1
            return "advance"
        self.attempts += 1
        if result.code.retryable and self.attempts < step.max_attempts:
            return "retry"
        target = step.on_error.get(result.code)
        if target:
            self.branch = target
            self.attempts = 0
            self.index += 1
            return "branch"
        return "failed"

    def call(self, step: PlanStep, harness: Harness) -> ToolCall | ToolResult:
        args = bind_arguments(step, self.outputs)
        if step.operation == "select_candidate":
            assert harness.request is not None
            selected = select_candidate(args["flights"], harness.request, self.tried)
            if selected is None:
                return ToolResult(code=ToolCode.NOT_FOUND)
            return ToolResult(
                code=ToolCode.OK,
                data={
                    "flight_id": selected.flight_id,
                    "fare_version": selected.fare.version,
                },
            )
        if step.operation == "book_seat":
            self.tried.add(args["flight_id"])
        return ToolCall(
            call_id=f"p{self.revision}-{step.step_id}-{self.attempts}",
            name=step.operation,
            arguments=args,
        )
