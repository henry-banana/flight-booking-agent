from enum import StrEnum
from typing import Literal, Protocol

from pydantic import JsonValue

from .models import BookingRequest, Record


class RunStatus(StrEnum):
    COMPLETED = "COMPLETED"
    NO_FEASIBLE_OPTION = "NO_FEASIBLE_OPTION"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
    APPROVAL_DENIED = "APPROVAL_DENIED"
    PLAN_FAILED = "PLAN_FAILED"
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"
    LOOP_DETECTED = "LOOP_DETECTED"
    STALLED = "STALLED"
    UNRECOVERABLE_ERROR = "UNRECOVERABLE_ERROR"

    @property
    def paused(self) -> bool:
        return self in {self.AWAITING_APPROVAL, self.NEEDS_CLARIFICATION}


HandoffKind = Literal["approval", "clarification", "informational"]


class Handoff(Record):
    handoff_id: str
    request_id: str
    kind: HandoffKind
    reason: str
    relevant_state: dict[str, JsonValue]
    side_effects: tuple[str, ...]
    attempted_actions: tuple[str, ...]
    question: str


class HumanResponse(Record):
    handoff_id: str
    request_id: str
    kind: HandoffKind
    payload: dict[str, JsonValue]


class RunResult(Record):
    status: RunStatus
    booking_id: str | None = None
    verified_success: bool = False
    summary: str
    handoff: Handoff | None = None


class AgentRuntime(Protocol):
    def start(self, request: BookingRequest) -> RunResult: ...
    def resume(self, response: HumanResponse) -> RunResult: ...
