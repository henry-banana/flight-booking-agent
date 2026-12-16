from datetime import date, datetime, time
from enum import StrEnum
from typing import Annotated, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Positive = Annotated[int, Field(strict=True, gt=0)]
NonNegative = Annotated[int, Field(strict=True, ge=0)]
Identifier = Annotated[str, Field(min_length=1)]
Airport = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Fare(Record):
    price_vnd: Positive
    refundable: bool
    version: Positive = 1


class Flight(Record):
    flight_id: Identifier
    origin: Airport
    destination: Airport
    departure_date: date
    departure_time: time
    airline: Identifier
    fare: Fare
    seats: NonNegative

    @model_validator(mode="after")
    def check_route(self) -> Self:
        if self.origin == self.destination:
            raise ValueError("Origin and destination must differ")
        return self


class PermissionPolicy(Record):
    allow_hold: bool = False
    allow_cancel_hold: bool = False
    auto_pay_max_vnd: Positive | None = None
    require_nonrefundable_approval: bool = True


class BookingConstraints(Record):
    origin: Airport
    destination: Airport
    departure_date: date
    depart_before: time | None = None
    max_price_vnd: Positive

    @model_validator(mode="after")
    def check_route(self) -> Self:
        if self.origin == self.destination:
            raise ValueError("Origin and destination must differ")
        return self


class BookingRequest(Record):
    request_id: Identifier
    passenger_id: Identifier
    constraints: BookingConstraints
    preferred_airline: str | None = None
    policy: PermissionPolicy


class RequestDraft(Record):
    request_id: Identifier
    passenger_id: Identifier
    origin: Airport | None = None
    destination: Airport | None = None
    departure_date: date | None = None
    depart_before: time | None = None
    max_price_vnd: Positive | None = None
    preferred_airline: str | None = None
    policy: PermissionPolicy = Field(default_factory=PermissionPolicy)


REQUEST_FIELDS = ("origin", "destination", "departure_date", "max_price_vnd")


class Clarification(Record):
    missing_fields: tuple[str, ...]


def validate_request(draft: RequestDraft) -> BookingRequest | Clarification:
    missing = tuple(field for field in REQUEST_FIELDS if getattr(draft, field) is None)
    if missing:
        return Clarification(missing_fields=missing)
    values = draft.model_dump()
    constraints = BookingConstraints.model_validate(
        {field: values.pop(field) for field in (*REQUEST_FIELDS, "depart_before")}
    )
    return BookingRequest(constraints=constraints, **values)


class BookingStatus(StrEnum):
    HELD = "HELD"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class PaymentStatus(StrEnum):
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class Booking(Record):
    booking_id: Identifier
    request_id: Identifier
    passenger_id: Identifier
    flight_id: Identifier
    fare_snapshot: Fare
    status: BookingStatus
    expires_at: AwareDatetime


class Payment(Record):
    payment_id: Identifier
    booking_id: Identifier
    amount_vnd: Positive
    idempotency_key: Identifier
    status: PaymentStatus


class Approval(Record):
    request_id: Identifier
    booking_id: Identifier
    amount_vnd: Positive
    fare_version: Positive
    action: str = "pay"
    approved: bool
    expires_at: AwareDatetime

    def matches(self, booking: Booking, now: datetime) -> bool:
        return (
            self.approved
            and self.action == "pay"
            and self.request_id == booking.request_id
            and self.booking_id == booking.booking_id
            and self.amount_vnd == booking.fare_snapshot.price_vnd
            and self.fare_version == booking.fare_snapshot.version
            and now < self.expires_at
        )


def matches_constraints(
    flight: Flight, fare: Fare, constraints: BookingConstraints
) -> bool:
    return (
        flight.origin == constraints.origin
        and flight.destination == constraints.destination
        and flight.departure_date == constraints.departure_date
        and (
            constraints.depart_before is None
            or flight.departure_time < constraints.depart_before
        )
        and fare.price_vnd <= constraints.max_price_vnd
    )


def rank_candidates(
    flights: list[Flight],
    constraints: BookingConstraints,
    preferred_airline: str | None,
) -> list[Flight]:
    return sorted(
        (f for f in flights if f.seats and matches_constraints(f, f.fare, constraints)),
        key=lambda f: (
            preferred_airline is not None and f.airline != preferred_airline,
            f.fare.price_vnd,
            f.departure_time,
            f.flight_id,
        ),
    )
