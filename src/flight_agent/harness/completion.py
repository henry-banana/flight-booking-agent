from flight_agent.domain.models import (
    BookingRequest,
    BookingStatus,
    PaymentStatus,
    matches_constraints,
)
from flight_agent.environment.store import EnvironmentSnapshot, MutationEvent


def verify_completion(
    request: BookingRequest,
    snapshot: EnvironmentSnapshot,
    ledger: tuple[MutationEvent, ...],
) -> str | None:
    owned = [
        b
        for b in snapshot.bookings
        if b.request_id == request.request_id
        and b.passenger_id == request.passenger_id
        and b.status == BookingStatus.CONFIRMED
    ]
    if len(owned) != 1:
        return None
    booking = owned[0]
    payments = [
        p
        for p in snapshot.payments
        if p.booking_id == booking.booking_id and p.status == PaymentStatus.SUCCEEDED
    ]
    mutations = [
        e.detail
        for e in ledger
        if e.kind == "pay" and e.detail.get("request_id") == request.request_id
    ]
    flight = next(
        (f for f in snapshot.flights if f.flight_id == booking.flight_id), None
    )
    if (
        len(payments) != 1
        or len(mutations) != 1
        or flight is None
        or payments[0].amount_vnd != booking.fare_snapshot.price_vnd
        or not matches_constraints(flight, booking.fare_snapshot, request.constraints)
    ):
        return None
    receipt = mutations[0]
    if (
        receipt.get("authorization") in {"policy", "grant"}
        and receipt.get("booking_id") == booking.booking_id
        and receipt.get("amount") == booking.fare_snapshot.price_vnd
        and receipt.get("fare_version") == booking.fare_snapshot.version
    ):
        return booking.booking_id
    return None
