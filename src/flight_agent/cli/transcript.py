import json
import sys
import threading
from collections.abc import Callable, Sequence
from time import monotonic
from typing import Any, Self, TypeGuard

from rich.console import Console
from rich.panel import Panel
from rich.status import Status
from rich.table import Table
from rich.text import Text

from flight_agent.application.intake import AIRLINES, AIRPORTS
from flight_agent.domain.contracts import Handoff, RunResult, RunStatus
from flight_agent.domain.models import Flight, RequestDraft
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


def _format_args(arguments: dict[str, Any], *, expanded: bool = False) -> str:
    if not arguments:
        return ""
    rendered = ", ".join(f"{key}={value}" for key, value in arguments.items())
    if not expanded and len(rendered) > 80:
        return rendered[:77] + "..."
    return rendered


def _format_flight_line(flight: dict[str, Any]) -> str:
    fid = flight.get("flight_id", "?")
    airline = flight.get("airline", "")
    origin = flight.get("origin", "?")
    destination = flight.get("destination", "?")
    dep_date = str(flight.get("departure_date", ""))
    dep_time = str(flight.get("departure_time", ""))[:5]
    raw_fare = flight.get("fare")
    fare = raw_fare if isinstance(raw_fare, dict) else {}
    price = fare.get("price_vnd")
    price_str = f"{price:,} VND" if _is_int(price) else str(price or "?")
    refundable = fare.get("refundable")
    ref_str = "refundable" if refundable else "non-refundable"
    seats = flight.get("seats", "?")
    return (
        f"{fid} ({airline}) · {origin}->{destination} {dep_date} {dep_time} · "
        f"{price_str} · {ref_str} · {seats} seats"
    )


def _format_tool_preview(
    tool_name: str,
    data: Any,
    message: Any,
    *,
    expanded: bool,
) -> list[str]:
    payload = data if isinstance(data, dict) else {}
    lines: list[str] = []

    if tool_name == "search_flights" and isinstance(payload.get("flights"), list):
        flights = [f for f in payload["flights"] if isinstance(f, dict)]
        if not flights:
            lines.append("(no matching flights found)")
        else:
            visible = flights if expanded else flights[:3]
            for flight in visible:
                lines.append(_format_flight_line(flight))
            remaining = len(flights) - len(visible)
            if remaining > 0:
                lines.append(
                    f"... (+{remaining} more flights, Ctrl+O or /trace for full details)"
                )
    elif tool_name == "check_seat" and isinstance(payload.get("flight"), dict):
        avail = payload.get("available")
        flight = payload["flight"]
        raw_fare = flight.get("fare")
        fare = raw_fare if isinstance(raw_fare, dict) else {}
        version = fare.get("version", "?")
        lines.append(
            f"{_format_flight_line(flight)} · available={avail} · fare v{version}"
        )
    elif tool_name in {"book_seat", "get_booking", "cancel_booking"} and isinstance(
        payload.get("booking"), dict
    ):
        booking = payload["booking"]
        fare = (
            booking.get("fare_snapshot")
            if isinstance(booking.get("fare_snapshot"), dict)
            else {}
        )
        price = fare.get("price_vnd")
        price_str = f"{price:,} VND" if _is_int(price) else str(price or "?")
        expires = booking.get("expires_at")
        exp_part = f" · expires {expires}" if expires else ""
        lines.append(
            f"{booking.get('booking_id', '?')} · {booking.get('flight_id', '?')} · "
            f"{booking.get('status', '?')} · {price_str}{exp_part}"
        )
    elif tool_name == "pay" and isinstance(payload.get("payment"), dict):
        payment = payload["payment"]
        amount = payment.get("amount_vnd")
        amount_str = f"{amount:,} VND" if _is_int(amount) else str(amount or "?")
        lines.append(
            f"{payment.get('payment_id', '?')} · {payment.get('booking_id', '?')} · "
            f"{amount_str} · {payment.get('status', '?')}"
        )
    else:
        if isinstance(message, str) and message.strip():
            lines.append(message.strip())
        if payload:
            dumped = json.dumps(
                payload, ensure_ascii=False, indent=2 if expanded else None, default=str
            )
            raw_lines = dumped.splitlines()
            visible_lines = raw_lines if expanded else raw_lines[:4]
            lines.extend(visible_lines)
            remaining = len(raw_lines) - len(visible_lines)
            if remaining > 0:
                lines.append(f"... (+{remaining} more lines, Ctrl+O to expand)")

    if not lines and isinstance(message, str) and message.strip():
        lines.append(message.strip())
    return lines


class BookingTranscript:
    def __init__(
        self,
        console: Console,
        *,
        on_usage: Callable[[int, int], None] | None = None,
        expand_tools: bool = False,
        show_thinking: bool = True,
        on_toggle: Callable[[bool, bool], None] | None = None,
    ) -> None:
        self.console = console
        self.waiting: Status = console.status("Thinking...", spinner="dots")
        self._on_usage = on_usage
        self.expand_tools = expand_tools
        self.show_thinking = show_thinking
        self._on_toggle = on_toggle
        self.input_tokens = 0
        self.output_tokens = 0
        self.counts: dict[str, int] = {}
        self.events: list[TraceEvent] = []
        self.started_at = monotonic()
        self._call_args: dict[str, str] = {}

    def stop(self) -> None:
        self.waiting.stop()

    def toggle_expand_tools(self) -> bool:
        self.expand_tools = not self.expand_tools
        if self._on_toggle is not None:
            self._on_toggle(self.expand_tools, self.show_thinking)
        state = "expanded" if self.expand_tools else "compact"
        self.console.print(f"  [Tool output: {state}]", style="dim cyan", markup=False)
        return self.expand_tools

    def toggle_show_thinking(self) -> bool:
        self.show_thinking = not self.show_thinking
        if self._on_toggle is not None:
            self._on_toggle(self.expand_tools, self.show_thinking)
        state = "visible" if self.show_thinking else "hidden"
        self.console.print(f"  [Thinking: {state}]", style="dim cyan", markup=False)
        return self.show_thinking

    def emit(self, event: TraceEvent) -> None:
        self.events.append(event)
        match event.event:
            case "model_call":
                phase = event.data.get("phase")
                label = "Planning..." if phase == "structured" else "Thinking..."
                self.waiting.update(f"{label} (Ctrl+O tools · Ctrl+T thinking)")
                self.waiting.start()
            case "model_retry":
                attempt = event.data.get("attempt", 1)
                max_retries = event.data.get("max_retries", 1)
                delay = event.data.get("delay", 0.0)
                category = event.data.get("category", "retry")
                self.waiting.update(
                    f"Retrying ({attempt}/{max_retries}) in {delay}s ({category})..."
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
                reasoning = event.data.get("reasoning")
                if isinstance(reasoning, str) and reasoning.strip():
                    self._render_thinking(reasoning.strip())
                assistant_text = event.data.get("assistant_text")
                if isinstance(assistant_text, str) and assistant_text.strip():
                    for line in assistant_text.strip().splitlines()[:6]:
                        self.console.print(f"  {line}", style="dim", markup=False)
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
                tool = event.data.get("tool")
                if call_id and isinstance(arguments, dict):
                    self._call_args[str(call_id)] = _format_args(
                        arguments, expanded=self.expand_tools
                    )
                if tool:
                    self.waiting.update(
                        f"Running {tool}... (Ctrl+O tools · Ctrl+T thinking)"
                    )
                    self.waiting.start()
            case "tool_result":
                self.stop()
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
                    preview = _format_tool_preview(
                        str(name),
                        event.data.get("data"),
                        event.data.get("message"),
                        expanded=self.expand_tools,
                    )
                    for line in preview:
                        self.console.print(f"      {line}", style="dim", markup=False)
            case "tool_rejected":
                self.stop()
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

    def _render_thinking(self, reasoning: str) -> None:
        if not self.show_thinking:
            self.console.print(
                "  thinking (hidden · Ctrl+T to show)",
                style="dim italic",
                markup=False,
            )
            return
        lines = [line.rstrip() for line in reasoning.splitlines() if line.strip()]
        if not lines:
            return
        visible = lines if self.expand_tools else lines[:3]
        self.console.print("  thinking:", style="dim italic", markup=False)
        for line in visible:
            self.console.print(f"    {line}", style="dim italic", markup=False)
        remaining = len(lines) - len(visible)
        if remaining > 0:
            self.console.print(
                f"    ... (+{remaining} more thinking lines, Ctrl+O or /trace)",
                style="dim",
                markup=False,
            )


class LiveKeyWatcher:
    """Watches Ctrl+O / Ctrl+T on Windows TTY while an agent turn is running."""

    def __init__(self, transcript: BookingTranscript | None) -> None:
        self._transcript = transcript
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def __enter__(self) -> Self:
        if (
            self._transcript is not None
            and sys.platform == "win32"
            and sys.stdin.isatty()
            and sys.stdout.isatty()
        ):
            self._stop.clear()
            self._thread = threading.Thread(target=self._poll, daemon=True)
            self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=0.3)
            self._thread = None

    def _poll(self) -> None:
        if sys.platform != "win32":
            return
        import msvcrt

        assert self._transcript is not None
        while not self._stop.is_set():
            if msvcrt.kbhit():
                key = msvcrt.getch()
                if key in {b"\x00", b"\xe0"} and msvcrt.kbhit():
                    msvcrt.getch()
                    continue
                if key == b"\x0f":  # Ctrl+O
                    self._transcript.toggle_expand_tools()
                elif key == b"\x14":  # Ctrl+T
                    self._transcript.toggle_show_thinking()
            self._stop.wait(0.05)


def render_trace_details(console: Console, events: Sequence[TraceEvent]) -> None:
    if not events:
        console.print(
            "No run trace available yet. Run a scenario or booking first.",
            style="yellow",
        )
        return
    console.print(
        Panel(
            Text(f"Detailed Trace ({len(events)} events)"),
            border_style="cyan",
            expand=False,
        )
    )
    for event in events:
        prefix = f"#{event.number:>2} +{event.elapsed:5.2f}s  {event.event}"
        data = event.data
        match event.event:
            case "model_result":
                usage = data.get("usage")
                usage_text = ""
                if isinstance(usage, dict):
                    usage_text = f" (in={usage.get('input_tokens', 0)}, out={usage.get('output_tokens', 0)})"
                console.print(f"{prefix}{usage_text}", style="cyan", markup=False)
                if isinstance(data.get("reasoning"), str):
                    console.print("  thinking:", style="dim italic", markup=False)
                    for line in data["reasoning"].splitlines():
                        console.print(f"    {line}", style="dim italic", markup=False)
                if isinstance(data.get("assistant_text"), str):
                    console.print(
                        f"  assistant: {data['assistant_text']}", markup=False
                    )
            case "model_retry":
                console.print(
                    f"{prefix}  attempt {data.get('attempt')}/{data.get('max_retries')} "
                    f"in {data.get('delay')}s ({data.get('category')})",
                    style="yellow",
                    markup=False,
                )
            case "tool_dispatched":
                args = json.dumps(
                    data.get("arguments", {}), ensure_ascii=False, default=str
                )
                console.print(
                    f"{prefix}  {data.get('tool')}({args})", style="blue", markup=False
                )
            case "tool_result":
                console.print(
                    f"{prefix}  {data.get('tool')} -> {data.get('code')}",
                    style="green" if data.get("code") == "OK" else "yellow",
                    markup=False,
                )
                for line in _format_tool_preview(
                    str(data.get("tool", "")),
                    data.get("data"),
                    data.get("message"),
                    expanded=True,
                ):
                    console.print(f"    {line}", style="dim", markup=False)
            case "plan":
                ops = " -> ".join(str(op) for op in data.get("operations", []))
                console.print(
                    f"{prefix}  rev {data.get('revision', 0)}: {ops}",
                    style="cyan",
                    markup=False,
                )
            case "plan_invalid":
                console.print(
                    f"{prefix}  attempt {data.get('attempt')}: {data.get('reason')}",
                    style="yellow",
                    markup=False,
                )
            case "outcome":
                console.print(
                    f"{prefix}  status={data.get('status')} booking={data.get('booking_id')}",
                    style="bold green"
                    if data.get("status") == "COMPLETED"
                    else "bold yellow",
                    markup=False,
                )
            case _:
                compact = (
                    json.dumps(data, ensure_ascii=False, default=str) if data else ""
                )
                line = f"{prefix}  {compact}" if compact else prefix
                console.print(line, style="dim", markup=False)


def render_flights_catalog(
    console: Console,
    title: str,
    flights: Sequence[Flight],
    *,
    show_reference: bool = False,
) -> None:
    if show_reference:
        airports = ", ".join(f"{code} ({label})" for code, label in AIRPORTS)
        airlines = ", ".join(f"{code} ({label})" for code, label in AIRLINES)
        console.print(
            Panel(
                Text(f"Airports: {airports}\nAirlines: {airlines}"),
                title="Simulated Aviation Reference",
                border_style="blue",
                expand=False,
            )
        )
    table = Table(title=title, show_lines=False)
    table.add_column("Flight", style="cyan", no_wrap=True)
    table.add_column("Airline", no_wrap=True)
    table.add_column("Route", no_wrap=True)
    table.add_column("Date", no_wrap=True)
    table.add_column("Time", no_wrap=True)
    table.add_column("Price (VND)", justify="right", no_wrap=True)
    table.add_column("Refundable", no_wrap=True)
    table.add_column("Seats", justify="right", no_wrap=True)
    for flight in flights:
        table.add_row(
            flight.flight_id,
            flight.airline,
            f"{flight.origin} -> {flight.destination}",
            flight.departure_date.isoformat(),
            flight.departure_time.strftime("%H:%M"),
            f"{flight.fare.price_vnd:,}",
            "Yes" if flight.fare.refundable else "No",
            str(flight.seats),
        )
    console.print(table)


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
        elapsed = monotonic() - transcript.started_at
        if elapsed >= 0.05:
            parts.append(f"{elapsed:.1f}s")
        if transcript.input_tokens or transcript.output_tokens:
            parts.append(
                f"↑{format_tokens(transcript.input_tokens)} ↓{format_tokens(transcript.output_tokens)}"
            )
        if parts:
            console.print("  " + " · ".join(parts), style="dim", markup=False)
