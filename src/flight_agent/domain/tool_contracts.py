from datetime import date
from enum import StrEnum
from typing import Any

from pydantic import Field

from .models import (
    Airport,
    Approval,
    Booking,
    BookingRequest,
    Identifier,
    Positive,
    Record,
)


class ToolCode(StrEnum):
    OK = "OK"
    INVALID = "INVALID"
    DENIED = "DENIED"
    NOT_FOUND = "NOT_FOUND"
    SEAT_UNAVAILABLE = "SEAT_UNAVAILABLE"
    PRICE_CHANGED = "PRICE_CHANGED"
    HOLD_EXPIRED = "HOLD_EXPIRED"
    TRANSIENT_ERROR = "TRANSIENT_ERROR"
    PERMANENT_ERROR = "PERMANENT_ERROR"
    TOOL_TIMEOUT = "TOOL_TIMEOUT"
    PAYMENT_DECLINED = "PAYMENT_DECLINED"
    PAYMENT_RESPONSE_LOST = "PAYMENT_RESPONSE_LOST"
    MALFORMED_RESPONSE = "MALFORMED_RESPONSE"

    @property
    def retryable(self) -> bool:
        return self in {self.TRANSIENT_ERROR, self.TOOL_TIMEOUT, self.PAYMENT_DECLINED}


class SearchArgs(Record):
    origin: Airport
    destination: Airport
    departure_date: date


class FlightArgs(Record):
    flight_id: Identifier


class HoldArgs(FlightArgs):
    expected_fare_version: Positive


class BookingArgs(Record):
    booking_id: Identifier


class PayArgs(BookingArgs):
    expected_amount_vnd: Positive


TOOLS: dict[str, type[Record]] = {
    "search_flights": SearchArgs,
    "check_seat": FlightArgs,
    "book_seat": HoldArgs,
    "cancel_booking": BookingArgs,
    "pay": PayArgs,
    "get_booking": BookingArgs,
    "get_payment": BookingArgs,
}


class ValidatedToolCall(Record):
    name: str
    args: dict[str, Any]


class AuthorizationContext(Record):
    request: BookingRequest
    approval: Approval | None = None

    def payment_allowed(self, booking: Booking, now: Any) -> bool:
        policy = self.request.policy
        if self.approval is not None and self.approval.matches(booking, now):
            return True
        return (
            policy.auto_pay_max_vnd is not None
            and booking.fare_snapshot.price_vnd <= policy.auto_pay_max_vnd
            and (
                booking.fare_snapshot.refundable
                or not policy.require_nonrefundable_approval
            )
        )


class ToolResult(Record):
    code: ToolCode
    data: dict[str, Any] = Field(default_factory=dict)
    message: str = ""


def validate_call(name: str, args: dict[str, Any]) -> ValidatedToolCall:
    return ValidatedToolCall(
        name=name, args=TOOLS[name].model_validate(args).model_dump()
    )


def tool_schemas() -> list[dict[str, Any]]:
    return [
        {
            "name": name,
            "description": name.replace("_", " "),
            "parameters": schema.model_json_schema(),
        }
        for name, schema in TOOLS.items()
    ]
