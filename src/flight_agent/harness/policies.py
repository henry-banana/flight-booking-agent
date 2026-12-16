from enum import StrEnum

from flight_agent.domain.models import (
    Booking,
    BookingRequest,
    BookingStatus,
    matches_constraints,
)
from flight_agent.domain.tool_contracts import AuthorizationContext, ValidatedToolCall
from flight_agent.environment.store import EnvironmentSnapshot


class Decision(StrEnum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    REQUIRE_APPROVAL = "REQUIRE_APPROVAL"


def authorize(
    call: ValidatedToolCall,
    request: BookingRequest,
    snapshot: EnvironmentSnapshot,
    authority: AuthorizationContext,
) -> tuple[Decision, Booking | None]:
    if call.name == "search_flights":
        match = all(
            getattr(request.constraints, name) == value
            for name, value in call.args.items()
        )
        return (Decision.ALLOW if match else Decision.DENY), None
    if call.name == "check_seat":
        return Decision.ALLOW, None
    if call.name == "book_seat":
        flight = next(
            (f for f in snapshot.flights if f.flight_id == call.args["flight_id"]), None
        )
        if (
            flight is None
            or not request.policy.allow_hold
            or not matches_constraints(flight, flight.fare, request.constraints)
        ):
            return Decision.DENY, None
        return Decision.ALLOW, None
    booking = snapshot.owned_booking(request, call.args["booking_id"])
    if booking is None:
        return Decision.DENY, None
    if call.name == "cancel_booking":
        return (
            Decision.ALLOW if request.policy.allow_cancel_hold else Decision.DENY
        ), booking
    if call.name != "pay":
        return Decision.ALLOW, booking
    if booking.status == BookingStatus.EXPIRED:
        return Decision.ALLOW, booking
    flight = next(f for f in snapshot.flights if f.flight_id == booking.flight_id)
    if (
        call.args["expected_amount_vnd"] != booking.fare_snapshot.price_vnd
        or not matches_constraints(flight, booking.fare_snapshot, request.constraints)
        or booking.status not in {BookingStatus.HELD, BookingStatus.CONFIRMED}
    ):
        return Decision.DENY, booking
    if booking.status == BookingStatus.CONFIRMED or authority.payment_allowed(
        booking, snapshot.now
    ):
        return Decision.ALLOW, booking
    return Decision.REQUIRE_APPROVAL, booking
