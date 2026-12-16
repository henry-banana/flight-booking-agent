from datetime import datetime, timedelta
from typing import Any

from pydantic import ValidationError

from flight_agent.domain.models import (
    Booking,
    BookingRequest,
    BookingStatus,
    Flight,
    Payment,
    PaymentStatus,
    Record,
    matches_constraints,
)
from flight_agent.domain.tool_contracts import (
    AuthorizationContext,
    ToolCode,
    ToolResult,
    ValidatedToolCall,
    validate_call,
)

from .scenarios import ScenarioInputs


class EnvironmentSnapshot(Record):
    now: datetime
    flights: tuple[Flight, ...]
    bookings: tuple[Booking, ...]
    payments: tuple[Payment, ...]

    def owned_booking(self, request: BookingRequest, booking_id: str) -> Booking | None:
        return next(
            (
                b
                for b in self.bookings
                if b.booking_id == booking_id
                and b.request_id == request.request_id
                and b.passenger_id == request.passenger_id
            ),
            None,
        )


class MutationEvent(Record):
    kind: str
    detail: dict[str, Any]


class MockEnvironment:
    def __init__(self, inputs: ScenarioInputs):
        self._initial = inputs
        self._now = inputs.initial_clock
        self._flights = {f.flight_id: f for f in inputs.flights}
        self._bookings: dict[str, Booking] = {}
        self._payments: dict[str, Payment] = {}
        self._ledger: list[MutationEvent] = []
        self._fault_counts: dict[int, int] = {}

    @classmethod
    def from_scenario(cls, inputs: ScenarioInputs) -> "MockEnvironment":
        return cls(inputs)

    def snapshot(self) -> EnvironmentSnapshot:
        return EnvironmentSnapshot(
            now=self._now,
            flights=tuple(self._flights.values()),
            bookings=tuple(self._bookings.values()),
            payments=tuple(self._payments.values()),
        ).model_copy(deep=True)

    def ledger(self) -> tuple[MutationEvent, ...]:
        return tuple(event.model_copy(deep=True) for event in self._ledger)

    def _record(self, kind: str, **detail: Any) -> None:
        self._ledger.append(MutationEvent(kind=kind, detail=detail))

    def _release(self, booking: Booking, status: BookingStatus) -> None:
        flight = self._flights[booking.flight_id]
        self._flights[flight.flight_id] = flight.model_copy(
            update={"seats": flight.seats + 1}
        )
        self._bookings[booking.booking_id] = booking.model_copy(
            update={"status": status}
        )
        self._record(status.value.lower(), booking_id=booking.booking_id)

    def advance_clock(self, seconds: int) -> None:
        if seconds < 0:
            raise ValueError("Logical time cannot move backwards")
        self._now += timedelta(seconds=seconds)
        for booking in tuple(self._bookings.values()):
            if booking.status == BookingStatus.HELD and booking.expires_at <= self._now:
                self._release(booking, BookingStatus.EXPIRED)

    def _fault(
        self, call: ValidatedToolCall, phase: str, original: ToolResult | None = None
    ) -> ToolResult | None:
        entity = call.args.get("flight_id") or call.args.get("booking_id")
        for index, rule in enumerate(self._initial.faults):
            if (
                rule.tool != call.name
                or rule.phase != phase
                or rule.entity_id not in {None, entity}
            ):
                continue
            if rule.effect == "PAYMENT_RESPONSE_LOST" and (
                original is None
                or original.code != ToolCode.OK
                or not original.data.get("committed")
            ):
                continue
            count = self._fault_counts.get(index, 0) + 1
            self._fault_counts[index] = count
            if count != rule.invocation:
                continue
            self._record(
                "fault",
                rule=index,
                tool=call.name,
                phase=phase,
                effect=rule.effect,
                entity=entity,
            )
            flight = self._flights.get(entity) if isinstance(entity, str) else None
            if rule.effect == "PRICE_CHANGED" and flight and rule.value is not None:
                fare = flight.fare.model_copy(
                    update={"price_vnd": rule.value, "version": flight.fare.version + 1}
                )
                self._flights[flight.flight_id] = flight.model_copy(
                    update={"fare": fare}
                )
            elif rule.effect == "SEAT_UNAVAILABLE" and flight:
                self._flights[flight.flight_id] = flight.model_copy(update={"seats": 0})
            elif rule.effect == "HOLD_EXPIRED":
                self.advance_clock(rule.value or self._initial.hold_seconds)
            elif rule.effect == "STALE_DATA":
                stale_flights = self._initial.flights
                if rule.value is not None and stale_flights:
                    stale = stale_flights[0]
                    lower = stale.fare.model_copy(
                        update={"price_vnd": max(1, rule.value - 450000)}
                    )
                    stale_flights = (
                        stale.model_copy(update={"fare": lower}),
                        *stale_flights[1:],
                    )
                return self._read_flights(call, stale_flights)
            else:
                return ToolResult(code=ToolCode(rule.effect))
        return None

    @staticmethod
    def _read_flights(
        call: ValidatedToolCall, flights: tuple[Flight, ...]
    ) -> ToolResult:
        if call.name == "check_seat":
            flight = next(
                (f for f in flights if f.flight_id == call.args["flight_id"]), None
            )
            return (
                ToolResult(
                    code=ToolCode.OK, data={"flight": flight.model_dump(mode="json")}
                )
                if flight
                else ToolResult(code=ToolCode.NOT_FOUND)
            )
        records = [
            f.model_dump(mode="json")
            for f in flights
            if all(getattr(f, field) == value for field, value in call.args.items())
        ]
        return ToolResult(code=ToolCode.OK, data={"flights": records})

    def execute(
        self,
        call: ValidatedToolCall,
        request: BookingRequest,
        authorization: AuthorizationContext,
    ) -> ToolResult:
        if authorization.request != request:
            return ToolResult(code=ToolCode.DENIED)
        try:
            call = validate_call(call.name, call.args)
        except (KeyError, ValidationError):
            return ToolResult(code=ToolCode.INVALID)
        self.advance_clock(1)
        rejected = self._fault(call, "pre")
        if rejected is not None:
            return rejected
        reply = self._execute(call, request, authorization)
        return self._fault(call, "post", reply) or reply

    def _execute(
        self,
        call: ValidatedToolCall,
        request: BookingRequest,
        auth: AuthorizationContext,
    ) -> ToolResult:
        if call.name in {"search_flights", "check_seat"}:
            if call.name == "search_flights" and any(
                getattr(request.constraints, field) != value
                for field, value in call.args.items()
            ):
                return ToolResult(code=ToolCode.DENIED)
            return self._read_flights(call, tuple(self._flights.values()))
        if call.name == "book_seat":
            return self._hold(call, request)
        booking = self.snapshot().owned_booking(request, call.args["booking_id"])
        if booking is None:
            return ToolResult(code=ToolCode.NOT_FOUND)
        if call.name == "get_booking":
            return ToolResult(
                code=ToolCode.OK, data={"booking": booking.model_dump(mode="json")}
            )
        payment = self._payments.get(booking.booking_id)
        if call.name == "get_payment":
            return ToolResult(
                code=ToolCode.OK,
                data={"payment": payment.model_dump(mode="json") if payment else None},
            )
        if call.name == "cancel_booking":
            if not request.policy.allow_cancel_hold or booking.status not in {
                BookingStatus.HELD,
                BookingStatus.CANCELLED,
            }:
                return ToolResult(code=ToolCode.DENIED)
            if booking.status == BookingStatus.HELD:
                self._release(booking, BookingStatus.CANCELLED)
            return ToolResult(
                code=ToolCode.OK,
                data={
                    "booking": self._bookings[booking.booking_id].model_dump(
                        mode="json"
                    )
                },
            )
        return self._pay(call, request, auth, booking, payment)

    def _hold(self, call: ValidatedToolCall, request: BookingRequest) -> ToolResult:
        if not request.policy.allow_hold:
            return ToolResult(code=ToolCode.DENIED)
        flight = self._flights.get(call.args["flight_id"])
        if flight is None:
            return ToolResult(code=ToolCode.NOT_FOUND)
        active = next(
            (
                b
                for b in self._bookings.values()
                if b.request_id == request.request_id
                and b.status in {BookingStatus.HELD, BookingStatus.CONFIRMED}
            ),
            None,
        )
        if active:
            if (
                active.passenger_id == request.passenger_id
                and active.flight_id == flight.flight_id
                and active.fare_snapshot.version == call.args["expected_fare_version"]
            ):
                return ToolResult(
                    code=ToolCode.OK, data={"booking": active.model_dump(mode="json")}
                )
            return ToolResult(code=ToolCode.DENIED)
        if flight.fare.version != call.args["expected_fare_version"]:
            return ToolResult(code=ToolCode.PRICE_CHANGED)
        if not matches_constraints(flight, flight.fare, request.constraints):
            return ToolResult(code=ToolCode.DENIED)
        if not flight.seats:
            return ToolResult(code=ToolCode.SEAT_UNAVAILABLE)
        booking = Booking(
            booking_id=f"{request.request_id}-B{len(self._bookings) + 1}",
            request_id=request.request_id,
            passenger_id=request.passenger_id,
            flight_id=flight.flight_id,
            fare_snapshot=flight.fare,
            status=BookingStatus.HELD,
            expires_at=self._now + timedelta(seconds=self._initial.hold_seconds),
        )
        self._flights[flight.flight_id] = flight.model_copy(
            update={"seats": flight.seats - 1}
        )
        self._bookings[booking.booking_id] = booking
        self._record(
            "hold",
            booking_id=booking.booking_id,
            flight_id=flight.flight_id,
            amount=flight.fare.price_vnd,
        )
        return ToolResult(
            code=ToolCode.OK, data={"booking": booking.model_dump(mode="json")}
        )

    def _pay(
        self,
        call: ValidatedToolCall,
        request: BookingRequest,
        auth: AuthorizationContext,
        booking: Booking,
        existing: Payment | None,
    ) -> ToolResult:
        amount = booking.fare_snapshot.price_vnd
        if amount != call.args["expected_amount_vnd"]:
            return ToolResult(code=ToolCode.PRICE_CHANGED)
        if existing:
            return ToolResult(
                code=ToolCode.OK,
                data={"payment": existing.model_dump(mode="json"), "committed": False},
            )
        if booking.status != BookingStatus.HELD:
            return ToolResult(
                code=ToolCode.HOLD_EXPIRED
                if booking.status == BookingStatus.EXPIRED
                else ToolCode.DENIED
            )
        if not matches_constraints(
            self._flights[booking.flight_id], booking.fare_snapshot, request.constraints
        ) or not auth.payment_allowed(booking, self._now):
            return ToolResult(code=ToolCode.DENIED)
        payment = Payment(
            payment_id=f"{booking.booking_id}-pay",
            booking_id=booking.booking_id,
            amount_vnd=amount,
            idempotency_key=f"{request.request_id}:{booking.booking_id}",
            status=PaymentStatus.SUCCEEDED,
        )
        confirmed = booking.model_copy(update={"status": BookingStatus.CONFIRMED})
        self._payments[booking.booking_id] = payment
        self._bookings[booking.booking_id] = confirmed
        self._record(
            "pay",
            booking_id=booking.booking_id,
            request_id=request.request_id,
            amount=amount,
            fare_version=booking.fare_snapshot.version,
            authorization="grant"
            if auth.approval and auth.approval.matches(booking, self._now)
            else "policy",
        )
        return ToolResult(
            code=ToolCode.OK,
            data={"payment": payment.model_dump(mode="json"), "committed": True},
        )
