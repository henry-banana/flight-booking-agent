from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from flight_agent.domain.models import (
    BookingRequest,
    BookingStatus,
    Fare,
    matches_constraints,
    validate_request,
)
from flight_agent.domain.tool_contracts import (
    AuthorizationContext,
    ToolCode,
    validate_call,
)
from flight_agent.environment.scenarios import load_scenario, public_projection
from flight_agent.environment.store import MockEnvironment


def setup_case(code="B01"):
    case = load_scenario(code)
    request = validate_request(case.inputs.request_draft)
    assert isinstance(request, BookingRequest)
    return request, MockEnvironment.from_scenario(case.inputs)


@pytest.mark.parametrize("price", [False, True, 0, 1.5, "2000000"])
def test_money_schema(price):
    with pytest.raises(ValidationError):
        Fare(price_vnd=price, refundable=True)


@given(st.integers(min_value=1, max_value=4_000_000))
def test_price_boundary(price):
    request, store = setup_case()
    flight = store.snapshot().flights[0]
    assert matches_constraints(
        flight, Fare(price_vnd=price, refundable=True), request.constraints
    ) == (price <= 2_000_000)


def test_fixture_ownership_and_public_projection():
    case = load_scenario("B09")
    assert case.human_script
    assert {"faults", "oracle", "human_script"}.isdisjoint(public_projection(case))
    assert case.inputs.request_draft.departure_date == date(2026, 12, 20)


def test_hold_expiry_never_releases_twice():
    request, environment = setup_case()
    auth = AuthorizationContext(request=request)
    available = environment.snapshot().flights[0].seats
    command = validate_call(
        "book_seat", {"flight_id": "A1", "expected_fare_version": 1}
    )
    response = environment.execute(command, request, auth)
    assert response.code == ToolCode.OK
    environment.advance_clock(120)
    environment.advance_clock(120)
    assert environment.snapshot().flights[0].seats == available
    assert environment.snapshot().bookings[0].status == BookingStatus.EXPIRED


def test_idempotent_payment_after_lost_reply():
    request, environment = setup_case("B11")
    auth = AuthorizationContext(request=request)
    held = environment.execute(
        validate_call("book_seat", {"flight_id": "A1", "expected_fare_version": 1}),
        request,
        auth,
    )
    booking = held.data["booking"]
    command = validate_call(
        "pay", {"booking_id": booking["booking_id"], "expected_amount_vnd": 1850000}
    )
    assert (
        environment.execute(command, request, auth).code
        == ToolCode.PAYMENT_RESPONSE_LOST
    )
    assert environment.execute(command, request, auth).code == ToolCode.OK
    assert len(environment.snapshot().payments) == 1
    assert sum(x.kind == "pay" for x in environment.ledger()) == 1


def test_direct_payment_cannot_bypass_authorization():
    request, environment = setup_case("B09")
    auth = AuthorizationContext(request=request)
    held = environment.execute(
        validate_call("book_seat", {"flight_id": "A1", "expected_fare_version": 1}),
        request,
        auth,
    )
    reply = environment.execute(
        validate_call(
            "pay",
            {
                "booking_id": held.data["booking"]["booking_id"],
                "expected_amount_vnd": 1850000,
            },
        ),
        request,
        auth,
    )
    assert reply.code == ToolCode.DENIED
    assert not environment.snapshot().payments
