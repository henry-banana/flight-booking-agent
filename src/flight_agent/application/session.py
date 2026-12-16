from collections.abc import Callable
from dataclasses import dataclass

from pydantic import ValidationError

from flight_agent.domain.contracts import (
    AgentRuntime,
    Handoff,
    HumanResponse,
    RunResult,
    RunStatus,
)
from flight_agent.domain.models import (
    REQUEST_FIELDS,
    Clarification,
    RequestDraft,
    validate_request,
)
from flight_agent.environment.store import (
    EnvironmentSnapshot,
    MockEnvironment,
    MutationEvent,
)
from flight_agent.harness.handoff import matches_handoff
from flight_agent.harness.limits import RunBudget
from flight_agent.harness.trace import TraceEvent, TraceRecorder


@dataclass
class RunEvidence:
    snapshot: EnvironmentSnapshot
    ledger: tuple[MutationEvent, ...]
    trace: tuple[TraceEvent, ...]
    counters: dict[str, int]
    active_seconds: float


class RunSession:
    def __init__(
        self,
        runtime: AgentRuntime,
        environment: MockEnvironment,
        trace: TraceRecorder,
        budget: RunBudget,
        close_model: Callable[[], None] | None = None,
    ):
        self.runtime = runtime
        self.environment = environment
        self.trace = trace
        self.budget = budget
        self._close_model = close_model
        self._draft: RequestDraft | None = None
        self._result: RunResult | None = None
        self._started_runtime = False

    def start(self, draft: RequestDraft) -> RunResult:
        if self._draft is not None:
            raise ValueError("This session was already started")
        self._draft = draft
        return self._intake()

    def _intake(self) -> RunResult:
        assert self._draft is not None
        try:
            request = validate_request(self._draft)
        except ValidationError:
            result = RunResult(
                status=RunStatus.UNRECOVERABLE_ERROR, summary="Invalid booking request."
            )
        else:
            if isinstance(request, Clarification):
                event = self.trace.emit(
                    "clarification_needed", missing=list(request.missing_fields)
                )
                handoff = Handoff(
                    handoff_id=f"{self._draft.request_id}-C{event.number}",
                    request_id=self._draft.request_id,
                    kind="clarification",
                    reason="Required booking information is missing",
                    relevant_state={"missing_fields": list(request.missing_fields)},
                    side_effects=(),
                    attempted_actions=(),
                    question=f"Provide {', '.join(request.missing_fields)}.",
                )
                self.budget.pause()
                result = RunResult(
                    status=RunStatus.NEEDS_CLARIFICATION,
                    summary=handoff.question,
                    handoff=handoff,
                )
            else:
                self._started_runtime = True
                result = self.runtime.start(request)
        self._result = result
        return result

    def resume(self, response: HumanResponse) -> RunResult:
        pending = (
            self._result.handoff
            if self._result and self._result.status.paused
            else None
        )
        if pending is None or not matches_handoff(pending, response):
            raise ValueError("Response does not match a pending handoff")
        if self._started_runtime:
            self._result = self.runtime.resume(response)
            return self._result
        assert self._draft is not None
        missing = {
            field for field in REQUEST_FIELDS if getattr(self._draft, field) is None
        }
        if not response.payload or not response.payload.keys() <= missing:
            raise ValueError("Only missing booking fields can be supplied")
        draft = RequestDraft.model_validate(
            {**self._draft.model_dump(), **response.payload}
        )
        if all(getattr(draft, field) is None for field in response.payload):
            raise ValueError("Clarification supplied no usable value")
        self._draft = draft
        self.budget.resume()
        self.trace.emit("clarified", fields=sorted(response.payload))
        return self._intake()

    def close(self) -> None:
        if self._close_model is not None:
            self._close_model()
            self._close_model = None

    def evidence(self) -> RunEvidence:
        return RunEvidence(
            self.environment.snapshot(),
            self.environment.ledger(),
            self.trace.events(),
            dict(self.budget.counts),
            self.budget.active,
        )
