from collections.abc import Callable
from typing import Any, TypeGuard

from rich.console import Console
from rich.panel import Panel
from rich.status import Status
from rich.text import Text

from flight_agent.domain.contracts import Handoff, RunResult, RunStatus
from flight_agent.domain.models import RequestDraft
from flight_agent.harness.trace import TraceEvent

_WARN_CODES = frozenset(
    {
        "TRANSIENT_ERROR",
        "TOOL_TIMEOUT",
        "PAYMENT_RESPONSE_LOST",
        "MALFORMED_RESPONSE",
        "PRICE_CHANGED",
        "HOLD_EXPIRED",
    }
)


def format_tokens(count: int) -> str:
    if count < 1000:
        return str(count)
    if count < 10000:
        return f"{count / 1000:.1f}k"
    if count < 1000000:
        return f"{round(count / 1000)}k"
    if count < 10000000:
        return f"{count / 1000000:.1f}M"
    return f"{round(count / 1000000)}M"


def _is_int(value: Any) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _format_args(arguments: dict[str, Any]) -> str:
    if not arguments:
        return ""
    rendered = ", ".join(f"{key}={value}" for key, value in arguments.items())
    if len(rendered) > 80:
        return rendered[:77] + "..."
    return rendered


class BookingTranscript:
    def __init__(
        self,
        console: Console,
        *,
        on_usage: Callable[[int, int], None] | None = None,
    ) -> None:
        self.console = console
        self.waiting: Status = console.status("Thinking...", spinner="dots")
        self._on_usage = on_usage
        self.input_tokens = 0
        self.output_tokens = 0
        self.counts: dict[str, int] = {}
        self._call_args: dict[str, str] = {}

    def stop(self) -> None:
        self.waiting.stop()

    def emit(self, event: TraceEvent) -> None:
        match event.event:
            case "model_call":
                phase = event.data.get("phase")
                self.waiting.update(
                    "Planning..." if phase == "structured" else "Thinking..."
                )
                self.waiting.start()
            case "model_result":
                self.stop()
                usage = event.data.get("usage")
                if isinstance(usage, dict):
                    raw_in = usage.get("input_tokens")
                    raw_out = usage.get("output_tokens")
                    inp = raw_in if _is_int(raw_in) else 0
                    out = raw_out if _is_int(raw_out) else 0
                    if inp or out:
                        self.input_tokens += inp
                        self.output_tokens += out
                        if self._on_usage is not None:
                            self._on_usage(inp, out)
            case "model_failure":
                self.stop()
                category = event.data.get("category", "error")
                self.console.print(
                    f"  ✗ model error  {category}", style="red", markup=False
                )
            case "plan":
                rev = event.data.get("revision", 0)
                operations = event.data.get("operations")
                if isinstance(operations, list) and operations:
                    ops = " → ".join(str(op) for op in operations)
                    self.console.print(
                        f"  plan rev {rev}  {ops}", style="dim cyan", markup=False
                    )
            case "plan_invalid":
                attempt = event.data.get("attempt", 1)
                reason = event.data.get("reason", "invalid plan")
                self.console.print(
                    f"  ! plan invalid (attempt {attempt}): {reason}",
                    style="yellow",
                    markup=False,
                )
            case "tool_dispatched":
                call_id = event.data.get("call_id")
                arguments = event.data.get("arguments")
                if call_id and isinstance(arguments, dict):
                    self._call_args[str(call_id)] = _format_args(arguments)
            case "tool_result":
                name = event.data.get("tool")
                code = event.data.get("code")
                call_id = event.data.get("call_id")
                args = self._call_args.pop(str(call_id), "") if call_id else ""
                if name and code:
                    call = f"{name}({args})" if args else str(name)
                    code_str = str(code)
                    if code_str == "OK":
                        icon, style = "✓", "green"
                    elif code_str in _WARN_CODES:
                        icon, style = "!", "yellow"
                    else:
                        icon, style = "✗", "red"
                    self.console.print(
                        f"  {icon} {call}  {code_str}", style=style, markup=False
                    )
            case "tool_rejected":
                name = event.data.get("tool")
                reason = event.data.get("reason")
                if name and reason:
                    self.console.print(
                        f"  ✗ {name}  {reason}", style="red", markup=False
                    )
            case "approval_required" | "clarification_needed":
                self.stop()
            case "reconciled":
                self.console.print(
                    "  ↺ Payment status reconciled.", style="cyan", markup=False
                )
            case "replan_requested":
                rev = event.data.get("revision")
                reason = event.data.get("reason")
                if rev is not None and reason:
                    self.console.print(
                        f"  ↻ Revising plan (rev {rev}: {reason}).",
                        style="yellow",
                        markup=False,
                    )
                else:
                    self.console.print(
                        "  ↻ Revising plan.", style="yellow", markup=False
                    )
            case "outcome":
                self.stop()
                raw_counts = event.data.get("counts")
                if isinstance(raw_counts, dict):
                    self.counts = {
                        str(k): int(v) for k, v in raw_counts.items() if _is_int(v)
                    }


def render_approval(console: Console, handoff: Handoff) -> None:
    state = handoff.relevant_state
    fare = state.get("fare_snapshot")
    fare_dict = fare if isinstance(fare, dict) else {}

    booking_id = state.get("booking_id")
    flight_id = state.get("flight_id")
    price_vnd = fare_dict.get("price_vnd", state.get("price_vnd"))
    fare_version = fare_dict.get("version", state.get("fare_version"))
    refundable = fare_dict.get("refundable", state.get("refundable"))
    baggage = fare_dict.get("baggage", state.get("baggage"))
    expires_at = state.get("expires_at")

    lines: list[str] = []
    if booking_id is not None:
        lines.append(f"Booking:      {booking_id}")
    if flight_id is not None:
        lines.append(f"Flight:       {flight_id}")
    if _is_int(price_vnd):
        lines.append(f"Exact price:  {price_vnd:,} VND")
    elif price_vnd is not None:
        lines.append(f"Exact price:  {price_vnd}")
    if fare_version is not None:
        lines.append(f"Fare version: v{fare_version}")
    if isinstance(refundable, bool):
        lines.append(f"Refundable:   {'Yes' if refundable else 'No'}")
    if baggage is not None:
        lines.append(f"Baggage:      {baggage}")
    if expires_at is not None:
        lines.append(f"Hold expires: {expires_at}")
    for effect in handoff.side_effects:
        lines.append(f"Note:         {effect}")
    if not lines:
        lines.append(handoff.reason)

    console.print(
        Panel(
            Text("\n".join(lines)),
            title="Approval Required",
            border_style="yellow",
            expand=False,
        )
    )


def render_request_confirmation(console: Console, draft: RequestDraft) -> None:
    route = f"{draft.origin or 'missing'} → {draft.destination or 'missing'}"
    dep_date = draft.departure_date.isoformat() if draft.departure_date else "missing"
    depart_before = draft.depart_before.isoformat() if draft.depart_before else "Any"
    max_price = (
        f"{draft.max_price_vnd:,} VND" if draft.max_price_vnd is not None else "missing"
    )
    airline = draft.preferred_airline or "Any"
    policy = draft.policy
    if policy.auto_pay_max_vnd is None:
        payment_rule = "Approval required before payment"
    else:
        payment_rule = (
            f"Auto-pay up to {policy.auto_pay_max_vnd:,} VND "
            "(non-refundable requires approval)"
        )
    lines = [
        f"Route:             {route}",
        f"Departure date:    {dep_date}",
        f"Depart before:     {depart_before}",
        f"Max price:         {max_price}",
        f"Preferred airline: {airline}",
        f"Seat hold:         {'Allowed' if policy.allow_hold else 'Denied'}",
        f"Cancel hold:       {'Allowed' if policy.allow_cancel_hold else 'Denied'}",
        f"Payment:           {payment_rule}",
    ]
    console.print(
        Panel(
            Text("\n".join(lines)),
            title="Confirm Booking Request",
            border_style="cyan",
            expand=False,
        )
    )


def render_result(
    console: Console, result: RunResult, transcript: BookingTranscript | None
) -> None:
    if result.status == RunStatus.COMPLETED:
        style = "bold green"
    elif result.status in {
        RunStatus.AWAITING_APPROVAL,
        RunStatus.APPROVAL_DENIED,
        RunStatus.NO_FEASIBLE_OPTION,
    }:
        style = "bold yellow"
    else:
        style = "bold red"

    console.print(Text.assemble((f"[{result.status.value}] ", style), result.summary))
    if result.handoff:
        for effect in result.handoff.side_effects:
            console.print(f"  {effect}", style="dim", markup=False)
    if transcript is not None:
        parts: list[str] = []
        calls = transcript.counts.get("model_calls")
        if calls:
            parts.append(f"calls: {calls}")
        tools = transcript.counts.get("tool_attempts") or transcript.counts.get(
            "tool_dispatches"
        )
        if tools:
            parts.append(f"tools: {tools}")
        if transcript.input_tokens or transcript.output_tokens:
            parts.append(
                f"↑{format_tokens(transcript.input_tokens)} ↓{format_tokens(transcript.output_tokens)}"
            )
        if parts:
            console.print("  " + " · ".join(parts), style="dim", markup=False)
