from datetime import timedelta

import pytest

from flight_agent.domain.models import Approval, BookingRequest, validate_request
from flight_agent.domain.tool_contracts import AuthorizationContext, validate_call
from flight_agent.environment.scenarios import load_scenario
from flight_agent.environment.store import MockEnvironment, MutationEvent
from flight_agent.harness.completion import verify_completion
from flight_agent.harness.policies import Decision, authorize


def make_hold(code="B01"):
    case = load_scenario(code)
    request = validate_request(case.inputs.request_draft)
    assert isinstance(request, BookingRequest)
    store = MockEnvironment.from_scenario(case.inputs)
    authority = AuthorizationContext(request=request)
    store.execute(
        validate_call("book_seat", {"flight_id": "A1", "expected_fare_version": 1}),
        request,
        authority,
    )
    return request, store, authority, store.snapshot().bookings[0]


def test_permission_and_ownership_branches():
    request, store, authority, booking = make_hold("B09")
    lookup = validate_call("get_booking", {"booking_id": booking.booking_id})
    payment = validate_call(
        "pay",
        {
            "booking_id": booking.booking_id,
            "expected_amount_vnd": booking.fare_snapshot.price_vnd,
        },
    )
    snapshot = store.snapshot()
    assert authorize(lookup, request, snapshot, authority)[0] == Decision.ALLOW
    assert (
        authorize(
            lookup,
            request.model_copy(update={"passenger_id": "other"}),
            snapshot,
            authority,
        )[0]
        == Decision.DENY
    )
    assert (
        authorize(payment, request, snapshot, authority)[0] == Decision.REQUIRE_APPROVAL
    )
    updated = AuthorizationContext(
        request=request,
        approval=Approval(
            request_id=request.request_id,
            booking_id=booking.booking_id,
            amount_vnd=booking.fare_snapshot.price_vnd,
            fare_version=booking.fare_snapshot.version,
            expires_at=snapshot.now + timedelta(seconds=4),
            approved=True,
        ),
    )
    assert authorize(payment, request, snapshot, updated)[0] == Decision.ALLOW
    wrong = payment.model_copy(
        update={"args": {"booking_id": booking.booking_id, "expected_amount_vnd": 1}}
    )
    assert authorize(wrong, request, snapshot, updated)[0] == Decision.DENY
    store.advance_clock(5)
    assert (
        authorize(payment, request, store.snapshot(), updated)[0]
        == Decision.REQUIRE_APPROVAL
    )
    cancel = validate_call("cancel_booking", {"booking_id": booking.booking_id})
    assert authorize(cancel, request, store.snapshot(), authority)[0] == Decision.ALLOW
    denied = request.model_copy(
        update={
            "policy": request.policy.model_copy(update={"allow_cancel_hold": False})
        }
    )
    assert (
        authorize(
            cancel, denied, store.snapshot(), AuthorizationContext(request=denied)
        )[0]
        == Decision.DENY
    )
    store.advance_clock(120)
    assert authorize(payment, request, store.snapshot(), updated)[0] == Decision.ALLOW
    assert store.execute(payment, request, updated).code.value == "HOLD_EXPIRED"


@pytest.mark.parametrize(
    "change",
    [
        "absent_payment",
        "wrong_amount",
        "wrong_receipt",
        "missing_flight",
        "wrong_quote_version",
        "duplicate_receipt",
        "wrong_route",
    ],
)
def test_completion_rejects_inconsistent_authoritative_state(change):
    request, store, authority, booking = make_hold()
    pay = validate_call(
        "pay", {"booking_id": booking.booking_id, "expected_amount_vnd": 1850000}
    )
    store.execute(pay, request, authority)
    snapshot, ledger = store.snapshot(), store.ledger()
    assert verify_completion(request, snapshot, ledger) == booking.booking_id
    if change == "absent_payment":
        snapshot = snapshot.model_copy(update={"payments": ()})
    elif change == "wrong_amount":
        snapshot = snapshot.model_copy(
            update={
                "payments": (snapshot.payments[0].model_copy(update={"amount_vnd": 1}),)
            }
        )
    elif change == "wrong_receipt":
        ledger = (
            *ledger[:-1],
            MutationEvent(
                kind="pay", detail={**ledger[-1].detail, "authorization": None}
            ),
        )
    elif change == "missing_flight":
        snapshot = snapshot.model_copy(update={"flights": ()})
    elif change == "wrong_quote_version":
        ledger = (
            *ledger[:-1],
            MutationEvent(kind="pay", detail={**ledger[-1].detail, "fare_version": 2}),
        )
    elif change == "duplicate_receipt":
        ledger = (*ledger, ledger[-1])
    else:
        request = request.model_copy(
            update={
                "constraints": request.constraints.model_copy(
                    update={"destination": "HAN"}
                )
            }
        )
    assert verify_completion(request, snapshot, ledger) is None


@pytest.mark.parametrize("flight_id", ["E1", "missing"])
def test_hold_guard_denies_invalid_or_over_budget_flight(flight_id):
    request, store, authority, _ = make_hold()
    selection = validate_call(
        "book_seat", {"flight_id": flight_id, "expected_fare_version": 1}
    )
    assert (
        authorize(selection, request, store.snapshot(), authority)[0] == Decision.DENY
    )
