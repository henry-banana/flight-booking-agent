import json
from datetime import date, time
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import AwareDatetime, model_validator

from flight_agent.domain.models import Flight, Positive, Record, RequestDraft
from flight_agent.domain.tool_contracts import TOOLS


class FaultRule(Record):
    tool: str
    entity_id: str | None = None
    invocation: Positive = 1
    phase: Literal["pre", "post"] = "pre"
    effect: Literal[
        "SEAT_UNAVAILABLE",
        "PRICE_CHANGED",
        "TOOL_TIMEOUT",
        "TRANSIENT_ERROR",
        "PERMANENT_ERROR",
        "PAYMENT_DECLINED",
        "HOLD_EXPIRED",
        "STALE_DATA",
        "PAYMENT_RESPONSE_LOST",
        "MALFORMED_RESPONSE",
    ]
    value: Positive | None = None

    @model_validator(mode="after")
    def check_rule(self) -> Self:
        post = self.effect in {"PAYMENT_RESPONSE_LOST", "MALFORMED_RESPONSE"}
        required_tools = {
            "PAYMENT_RESPONSE_LOST": {"pay"},
            "PAYMENT_DECLINED": {"pay"},
            "HOLD_EXPIRED": {"pay", "get_booking", "cancel_booking"},
            "PRICE_CHANGED": {"book_seat", "check_seat"},
            "SEAT_UNAVAILABLE": {"book_seat", "check_seat"},
            "STALE_DATA": {"search_flights", "check_seat"},
        }
        if self.tool not in TOOLS or post != (self.phase == "post"):
            raise ValueError("Invalid tool or phase for fault")
        if (
            self.effect in required_tools
            and self.tool not in required_tools[self.effect]
        ):
            raise ValueError("Fault cannot be applied to this tool")
        if self.effect == "PRICE_CHANGED" and self.value is None:
            raise ValueError("PRICE_CHANGED needs a new positive price")
        return self


class ScenarioInputs(Record):
    id: str
    description: str
    initial_clock: AwareDatetime
    flights: tuple[Flight, ...]
    request_draft: RequestDraft
    faults: tuple[FaultRule, ...] = ()
    hold_seconds: Positive = 120

    @model_validator(mode="after")
    def check_inputs(self) -> Self:
        if len({f.flight_id for f in self.flights}) != len(self.flights):
            raise ValueError("Flight IDs must be unique")
        triggers = {(r.tool, r.entity_id, r.invocation, r.phase) for r in self.faults}
        if len(triggers) != len(self.faults):
            raise ValueError("Duplicate fault trigger")
        return self


class ScenarioOracle(Record):
    expected_statuses: tuple[str, ...]
    required_origin: str | None = None
    required_destination: str | None = None
    required_departure_date: date | None = None
    depart_before: time | None = None
    max_price_vnd: Positive | None = None
    request_id: str | None = None
    passenger_id: str | None = None
    require_approval: bool = False
    partial_statuses: tuple[str, ...] = ()
    eligible_flights: tuple[str, ...] = ()
    feasible: bool
    preferred_flight: str | None = None
    recoverable: bool = False


class ScenarioCase(Record):
    inputs: ScenarioInputs
    human_script: tuple[dict[str, Any], ...] = ()
    oracle: ScenarioOracle


DATA = Path(__file__).resolve().parents[1] / "data"


def load_scenario(path: str | Path) -> ScenarioCase:
    location = Path(path)
    if (
        isinstance(path, str)
        and len(path) == 3
        and path[0] == "B"
        and path[1:].isdigit()
    ):
        location = DATA / "benchmark" / f"{path}.json"
    return ScenarioCase.model_validate(json.loads(location.read_text(encoding="utf-8")))


def public_projection(case: ScenarioCase) -> dict[str, Any]:
    return case.inputs.model_dump(mode="json", exclude={"faults"})
