import json
import re
from datetime import UTC, date, datetime, time, timedelta
from uuid import uuid4

from pydantic import ValidationError

from flight_agent.domain.models import (
    Airport,
    Fare,
    Flight,
    PermissionPolicy,
    Positive,
    Record,
    RequestDraft,
)
from flight_agent.environment.scenarios import ScenarioInputs
from flight_agent.llm.contracts import Message, ModelPort
from flight_agent.llm.parsing import extract_json_payload

AIRPORTS: tuple[tuple[str, str], ...] = (
    ("SGN", "Ho Chi Minh City (Tan Son Nhat)"),
    ("HAN", "Hanoi (Noi Bai)"),
    ("DAD", "Da Nang"),
    ("CXR", "Nha Trang (Cam Ranh)"),
    ("PQC", "Phu Quoc"),
)

AIRLINES: tuple[tuple[str, str], ...] = (
    ("VN", "Vietnam Airlines"),
    ("VJ", "Vietjet Air"),
    ("QH", "Bamboo Airways"),
)


class ExtractedRequest(Record):
    origin: Airport | None = None
    destination: Airport | None = None
    departure_date: date | None = None
    depart_before: time | None = None
    max_price_vnd: Positive | None = None
    preferred_airline: str | None = None


def is_empty_draft(draft: RequestDraft) -> bool:
    return (
        draft.origin is None
        and draft.destination is None
        and draft.departure_date is None
        and draft.depart_before is None
        and draft.max_price_vnd is None
        and draft.preferred_airline is None
    )


def extract_request(
    text: str, model: ModelPort, *, today: date | None = None
) -> RequestDraft:
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("Booking request cannot be empty.")
    reference_date = today or date.today()
    system = Message(
        role="system",
        content=(
            "Extract flight booking constraints from the user request into JSON matching the schema.\n"
            f"Today's date is {reference_date.isoformat()}.\n"
            "Rules:\n"
            "- Use 3-letter uppercase IATA codes for origin/destination "
            "(Ho Chi Minh/Saigon=SGN, Hanoi=HAN, Da Nang=DAD, Nha Trang=CXR, Phu Quoc=PQC).\n"
            "- Convert VND amounts like '2 triệu' or '2tr' to integer VND (2000000).\n"
            "- Format departure_date as YYYY-MM-DD and depart_before as HH:MM:SS.\n"
            "- Use null for any field not stated in the request. Never invent permissions.\n"
            "- Return only valid JSON.\n"
            f"Schema: {json.dumps(ExtractedRequest.model_json_schema())}"
        ),
    )
    reply = model.invoke(
        [system, Message(role="user", content=cleaned)],
        [],
        schema=ExtractedRequest.model_json_schema(),
    )
    try:
        parsed = ExtractedRequest.model_validate_json(
            extract_json_payload(reply.message.content)
        )
    except ValidationError as exc:
        raise ValueError(
            "Could not parse the booking request into a valid schema."
        ) from exc
    return RequestDraft(
        request_id=f"REQ-{uuid4().hex[:6].upper()}",
        passenger_id="USER",
        origin=parsed.origin,
        destination=parsed.destination,
        departure_date=parsed.departure_date,
        depart_before=parsed.depart_before,
        max_price_vnd=parsed.max_price_vnd,
        preferred_airline=parsed.preferred_airline,
        policy=PermissionPolicy(
            allow_hold=True,
            allow_cancel_hold=True,
            auto_pay_max_vnd=None,
            require_nonrefundable_approval=True,
        ),
    )


def build_live_catalog(draft: RequestDraft) -> ScenarioInputs:
    origin = draft.origin or "SGN"
    destination = draft.destination or ("HAN" if origin == "DAD" else "DAD")
    if origin == destination:
        destination = "HAN" if origin != "HAN" else "DAD"
    departure_date = draft.departure_date or (date.today() + timedelta(days=3))
    budget = draft.max_price_vnd or 2_000_000
    preferred = draft.preferred_airline or "VN"
    alt_airline = "VJ" if preferred != "VJ" else "QH"
    alt_origin = "CXR" if origin != "CXR" else "PQC"
    alt_destination = "HAN" if alt_origin != "HAN" else "DAD"

    cheap_nonref = max(450_000, int(budget * 0.72 // 10_000 * 10_000))
    ref_morning = max(550_000, int(budget * 0.88 // 10_000 * 10_000))
    afternoon = max(400_000, int(budget * 0.65 // 10_000 * 10_000))
    over_budget = max(budget + 350_000, int(budget * 1.25 // 10_000 * 10_000))

    flights = (
        Flight(
            flight_id=f"{alt_airline}101",
            origin=origin,
            destination=destination,
            departure_date=departure_date,
            departure_time=time(7, 30),
            airline=alt_airline,
            fare=Fare(price_vnd=cheap_nonref, refundable=False, version=1),
            seats=3,
        ),
        Flight(
            flight_id=f"{preferred}202",
            origin=origin,
            destination=destination,
            departure_date=departure_date,
            departure_time=time(9, 15),
            airline=preferred,
            fare=Fare(price_vnd=ref_morning, refundable=True, version=1),
            seats=4,
        ),
        Flight(
            flight_id=f"{preferred}305",
            origin=origin,
            destination=destination,
            departure_date=departure_date,
            departure_time=time(15, 45),
            airline=preferred,
            fare=Fare(price_vnd=afternoon, refundable=True, version=1),
            seats=5,
        ),
        Flight(
            flight_id=f"{preferred}408",
            origin=origin,
            destination=destination,
            departure_date=departure_date,
            departure_time=time(8, 0),
            airline=preferred,
            fare=Fare(price_vnd=over_budget, refundable=True, version=1),
            seats=2,
        ),
        Flight(
            flight_id="QH901",
            origin=alt_origin,
            destination=alt_destination,
            departure_date=departure_date,
            departure_time=time(10, 0),
            airline="QH",
            fare=Fare(price_vnd=ref_morning, refundable=True, version=1),
            seats=2,
        ),
    )
    return ScenarioInputs(
        id=draft.request_id,
        description=f"User booking {origin} -> {destination}",
        initial_clock=datetime.now(UTC),
        flights=flights,
        request_draft=draft,
        faults=(),
        hold_seconds=300,
    )


_VND_PATTERN = re.compile(
    r"^\s*([0-9]+(?:[.,][0-9]+)?)\s*(tr|triệu|trieu|m|k)?\s*(?:vnd|đ|d)?\s*$",
    re.IGNORECASE,
)


def parse_vnd(raw: str) -> int:
    normalized = raw.strip().replace("_", "")
    # Treat comma-separated thousands like "2,000,000" or dot-separated "2.000.000" as plain digits.
    if re.fullmatch(r"[0-9]{1,3}(?:,[0-9]{3})+", normalized):
        normalized = normalized.replace(",", "")
    elif re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{3})+", normalized):
        normalized = normalized.replace(".", "")
    else:
        normalized = normalized.replace(",", ".")
    match = _VND_PATTERN.match(normalized)
    if not match:
        raise ValueError("Enter a positive VND amount (for example 2000000 or 2tr).")
    amount = float(match.group(1))
    unit = (match.group(2) or "").lower()
    if unit in {"tr", "triệu", "trieu", "m"}:
        amount *= 1_000_000
    elif unit == "k":
        amount *= 1_000
    value = round(amount)
    if value <= 0:
        raise ValueError("Max price must be greater than zero.")
    return value
