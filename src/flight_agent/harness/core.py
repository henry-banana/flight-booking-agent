import json
from collections import Counter
from typing import Any

from pydantic import ValidationError

from flight_agent.domain.contracts import Handoff, HumanResponse, RunResult, RunStatus
from flight_agent.domain.models import (
    Approval,
    Booking,
    BookingRequest,
    BookingStatus,
    rank_candidates,
)
from flight_agent.domain.tool_contracts import (
    AuthorizationContext,
    ToolCode,
    ToolResult,
    validate_call,
)
from flight_agent.environment.store import MockEnvironment
from flight_agent.llm.contracts import (
    Message,
    ModelError,
    ModelPort,
    ModelReply,
    ToolCall,
)
from flight_agent.llm.parsing import split_thinking

from .completion import verify_completion
from .handoff import matches_handoff
from .limits import RunBudget
from .policies import Decision, authorize
from .trace import TraceRecorder


class Harness:
    def __init__(
        self, environment: MockEnvironment, budget: RunBudget, trace: TraceRecorder
    ):
        self.environment = environment
        self.budget = budget
        self.trace = trace
        self.request: BookingRequest | None = None
        self._approval: Approval | None = None
        self._pending: tuple[Handoff, ToolCall, Booking] | None = None
        self._last_action: str | None = None
        self._repeat = 0
        self._stalled = 0
        self._known: set[str] = set()
        self._retry_counts: Counter[str] = Counter()
        self._searched = False
        self._search_failed = False

    def begin(self, request: BookingRequest) -> None:
        self.request = request
        self.trace.emit("started", request_id=request.request_id)

    def invoke(
        self,
        model: ModelPort,
        messages: list[Message],
        tools: list[dict[str, Any]],
        *,
        schema: dict[str, Any] | None = None,
    ) -> ModelReply:
        timeout = self.budget.start_model()
        phase = "decision" if tools else "structured"
        self.trace.emit("model_call", phase=phase)
        reply = model.invoke(messages, tools, schema=schema, timeout=timeout)
        self.budget.record_usage(reply.usage.total_tokens if reply.usage else None)
        inline_thought, visible_text = split_thinking(reply.message.content)
        reasoning = reply.reasoning or inline_thought
        extra: dict[str, Any] = {}
        if reasoning:
            extra["reasoning"] = reasoning[:2000]
        if phase == "decision" and visible_text:
            extra["assistant_text"] = visible_text[:1200]
        if reply.message.tool_calls:
            extra["tool_calls"] = [
                {
                    "call_id": call.call_id,
                    "tool": call.name,
                    "arguments": call.arguments,
                }
                for call in reply.message.tool_calls
            ]
        self.trace.emit(
            "model_result",
            finish_reason=reply.finish_reason,
            usage=reply.usage.model_dump() if reply.usage else None,
            backend=reply.metadata,
            **extra,
        )
        return reply

    def final(
        self,
        status: RunStatus,
        summary: str,
        *,
        booking_id: str | None = None,
        handoff: Handoff | None = None,
    ) -> RunResult:
        result = RunResult(
            status=status,
            booking_id=booking_id,
            verified_success=status == RunStatus.COMPLETED,
            summary=summary,
            handoff=handoff,
        )
        self.trace.emit(
            "outcome",
            status=status.value,
            booking_id=booking_id,
            counts=dict(self.budget.counts),
        )
        return result

    def terminal(self) -> RunResult | None:
        assert self.request is not None
        snap = self.environment.snapshot()
        booking = verify_completion(self.request, snap, self.environment.ledger())
        if booking:
            return self.final(
                RunStatus.COMPLETED,
                f"Verified paid booking {booking}.",
                booking_id=booking,
            )
        if self._search_failed and not self._searched:
            return self.final(
                RunStatus.UNRECOVERABLE_ERROR,
                "Flight search is unavailable in this scenario.",
            )
        active = any(
            b.request_id == self.request.request_id and b.status == BookingStatus.HELD
            for b in snap.bookings
        )
        if (
            self._searched
            and not active
            and not rank_candidates(
                list(snap.flights),
                self.request.constraints,
                self.request.preferred_airline,
            )
        ):
            return self.final(
                RunStatus.NO_FEASIBLE_OPTION,
                "No eligible flight is available in the mock inventory.",
            )
        if (
            not self.budget.can_act()
            or self.budget.counts["tool_attempts"] >= self.budget.limits.tool_attempts
        ):
            return self.final(RunStatus.BUDGET_EXHAUSTED, "Execution limit reached.")
        if self._repeat >= self.budget.limits.same_action:
            return self.final(
                RunStatus.LOOP_DETECTED, "Repeated action made no progress."
            )
        if self._stalled >= self.budget.limits.stalled_cycles:
            return self.final(
                RunStatus.STALLED, "No progress within the allowed cycles."
            )
        return None

    def model_failure(self, error: ModelError) -> RunResult:
        self.trace.emit("model_failure", category=error.category)
        status = (
            RunStatus.BUDGET_EXHAUSTED
            if error.category in {"budget", "deadline"}
            else RunStatus.UNRECOVERABLE_ERROR
        )
        return self.terminal() or self.final(
            status, f"Model operation stopped ({error.category})."
        )

    def reject_batch(self, calls: tuple[ToolCall, ...]) -> list[Message]:
        self.budget.counts["tool_attempts"] += len(calls)
        self._stalled += 1
        replies = []
        for call in calls:
            self.trace.emit(
                "tool_rejected",
                call_id=call.call_id,
                tool=call.name,
                reason="invalid_batch",
            )
            replies.append(
                self.feedback(
                    call,
                    ToolResult(
                        code=ToolCode.INVALID,
                        message="Send exactly one complete tool call.",
                    ),
                )
            )
        return replies

    @staticmethod
    def feedback(call: ToolCall, result: ToolResult) -> Message:
        return Message(
            role="tool", tool_call_id=call.call_id, content=result.model_dump_json()
        )

    def dispatch(self, call: ToolCall) -> ToolResult | RunResult:
        assert self.request is not None
        if self._pending is not None:
            return self.final(
                RunStatus.AWAITING_APPROVAL,
                "Approval is pending.",
                handoff=self._pending[0],
            )
        if (
            not self.budget.can_act()
            or self.budget.counts["tool_attempts"] >= self.budget.limits.tool_attempts
        ):
            return self.terminal() or self.final(
                RunStatus.BUDGET_EXHAUSTED, "Tool attempt limit reached."
            )
        self.budget.counts["tool_attempts"] += 1
        try:
            if not call.valid:
                raise ValueError("Invalid arguments")
            validated = validate_call(call.name, call.arguments)
        except (KeyError, ValueError, ValidationError):
            self._observe(call, False)
            self.trace.emit(
                "tool_rejected", tool=call.name, call_id=call.call_id, reason="invalid"
            )
            return ToolResult(code=ToolCode.INVALID)
        snapshot = self.environment.snapshot()
        authority = AuthorizationContext(request=self.request, approval=self._approval)
        decision, booking = authorize(validated, self.request, snapshot, authority)
        self.trace.emit(
            "authorization",
            call_id=call.call_id,
            tool=call.name,
            decision=decision.value,
        )
        if decision == Decision.DENY:
            self._observe(call, False)
            self.trace.emit(
                "tool_rejected", call_id=call.call_id, tool=call.name, reason="denied"
            )
            return ToolResult(code=ToolCode.DENIED)
        if decision == Decision.REQUIRE_APPROVAL and booking:
            return self._pause(call, booking)
        fingerprint = self._fingerprint(call)
        if self._retry_counts[fingerprint] > self.budget.limits.transient_retries:
            self._observe(call, False)
            self.trace.emit(
                "tool_rejected",
                call_id=call.call_id,
                tool=call.name,
                reason="retry_limit",
            )
            return ToolResult(
                code=ToolCode.PERMANENT_ERROR, message="Tool retry limit reached."
            )
        self.budget.counts["tool_dispatches"] += 1
        self.trace.emit(
            "tool_dispatched",
            call_id=call.call_id,
            tool=call.name,
            arguments=call.arguments,
        )
        dispatch_reply = self.environment.execute(validated, self.request, authority)
        reply = dispatch_reply
        self.trace.emit(
            "tool_result",
            call_id=call.call_id,
            tool=call.name,
            code=dispatch_reply.code.value,
            data=dispatch_reply.data,
            message=dispatch_reply.message,
        )
        if dispatch_reply.code.retryable:
            self._retry_counts[fingerprint] += 1
        else:
            self._retry_counts.pop(fingerprint, None)
        updated = self.environment.snapshot()
        if (
            dispatch_reply.code
            in {ToolCode.PAYMENT_RESPONSE_LOST, ToolCode.MALFORMED_RESPONSE}
            and call.name == "pay"
        ):
            paid = verify_completion(self.request, updated, self.environment.ledger())
            self.trace.emit(
                "reconciled",
                call_id=call.call_id,
                via="canonical_read",
                booking_id=paid,
            )
            if paid is None:
                context = Handoff(
                    handoff_id=f"{self.request.request_id}-uncertain",
                    request_id=self.request.request_id,
                    kind="informational",
                    reason="Payment outcome is uncertain",
                    relevant_state={
                        "booking_id": str(call.arguments.get("booking_id", ""))
                    },
                    side_effects=("Payment may have been committed.",),
                    attempted_actions=("pay",),
                    question="Check the payment and booking status before starting another attempt.",
                )
                return self.final(
                    RunStatus.UNRECOVERABLE_ERROR,
                    "Payment outcome could not be reconciled.",
                    handoff=context,
                )
            reply = ToolResult(
                code=ToolCode.OK,
                data={"booking_id": paid},
                message="Payment reconciled.",
            )
        if call.name == "search_flights":
            self._searched = self._searched or reply.code == ToolCode.OK
            self._search_failed = (
                self._search_failed or reply.code == ToolCode.PERMANENT_ERROR
            )
        observed = reply.data.get("flights") or (
            [reply.data["flight"]] if "flight" in reply.data else []
        )
        known = {item["flight_id"] for item in observed}
        progressed = bool(known - self._known) or (
            snapshot.flights,
            snapshot.bookings,
            snapshot.payments,
        ) != (updated.flights, updated.bookings, updated.payments)
        self._known.update(known)
        self._observe(call, progressed)
        return reply

    def _pause(self, call: ToolCall, booking: Booking) -> RunResult:
        assert self.request is not None
        event = self.trace.emit(
            "approval_required", booking_id=booking.booking_id, call_id=call.call_id
        )
        handoff = Handoff(
            handoff_id=f"{self.request.request_id}-H{event.number}",
            request_id=self.request.request_id,
            kind="approval",
            reason="This payment requires approval",
            relevant_state=booking.model_dump(mode="json"),
            side_effects=("A simulated seat is held.",),
            attempted_actions=tuple(
                event.data["tool"]
                for event in self.trace.events()
                if event.event == "tool_dispatched"
            ),
            question=f"Approve payment of {booking.fare_snapshot.price_vnd:,} VND for {booking.flight_id}?",
        )
        self._pending = (handoff, call, booking)
        self.budget.pause()
        return self.final(
            RunStatus.AWAITING_APPROVAL, handoff.question, handoff=handoff
        )

    def resume(
        self, response: HumanResponse
    ) -> tuple[ToolCall, ToolResult] | RunResult:
        if self._pending is None:
            raise ValueError("No pending approval")
        handoff, call, booking = self._pending
        if (
            not matches_handoff(handoff, response)
            or type(response.payload.get("approved")) is not bool
        ):
            raise ValueError("Response does not match the pending approval")
        required: dict[str, Any] = {
            "booking_id": booking.booking_id,
            "amount_vnd": booking.fare_snapshot.price_vnd,
            "fare_version": booking.fare_snapshot.version,
        }
        if any(
            type(response.payload.get(k)) is not type(v) or response.payload.get(k) != v
            for k, v in required.items()
        ):
            raise ValueError("Response does not match the locked terms")
        self._pending = None
        self.budget.resume()
        self.trace.emit(
            "approval_response",
            handoff_id=handoff.handoff_id,
            approved=response.payload["approved"],
        )
        if not response.payload["approved"]:
            return self.final(
                RunStatus.APPROVAL_DENIED,
                "Payment declined by the user. The hold may remain until expiry.",
            )
        self._approval = Approval(
            request_id=booking.request_id,
            expires_at=booking.expires_at,
            approved=True,
            **required,
        )
        reply = self.dispatch(call)
        return (call, reply) if isinstance(reply, ToolResult) else reply

    def summarize_progress(self, *, revision: bool = False) -> None:
        if revision:
            self._stalled = 0
            self._repeat = 0

    @staticmethod
    def _fingerprint(call: ToolCall) -> str:
        return call.name + ":" + json.dumps(call.arguments, sort_keys=True)

    def _observe(self, call: ToolCall, progressed: bool) -> None:
        fingerprint = self._fingerprint(call)
        self._repeat = (
            0
            if progressed
            else self._repeat + 1
            if self._last_action == fingerprint
            else 1
        )
        self._last_action = fingerprint
        self._stalled = 0 if progressed else self._stalled + 1
