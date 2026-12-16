from collections.abc import Callable
from datetime import UTC, datetime
from time import monotonic
from typing import Any

from flight_agent.configuration.redaction import redact
from flight_agent.domain.models import Record


class TraceEvent(Record):
    number: int
    time: datetime
    elapsed: float
    event: str
    data: dict[str, Any]


class TraceRecorder:
    def __init__(
        self,
        secrets: tuple[str, ...] = (),
        on_event: Callable[[TraceEvent], None] | None = None,
    ):
        self._start = monotonic()
        self._events: list[TraceEvent] = []
        self._secrets = secrets
        self._on_event = on_event

    def emit(self, event: str, **data: Any) -> TraceEvent:
        record = TraceEvent(
            number=len(self._events) + 1,
            time=datetime.now(UTC),
            elapsed=monotonic() - self._start,
            event=event,
            data=redact(data, self._secrets),
        )
        self._events.append(record)
        if self._on_event is not None:
            self._on_event(record.model_copy(deep=True))
        return record

    def events(self) -> tuple[TraceEvent, ...]:
        return tuple(event.model_copy(deep=True) for event in self._events)
