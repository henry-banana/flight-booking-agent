from typing import Any, Self

from pydantic import Field, model_validator

from .models import BookingRequest, Flight, Identifier, Record, rank_candidates
from .tool_contracts import ToolCode


class OutputRef(Record):
    step_id: Identifier
    field: Identifier


class Reference(Record):
    ref: OutputRef


class PlanStep(Record):
    step_id: Identifier
    operation: str
    arguments: dict[str, str | int | bool | Reference]
    depends_on: tuple[str, ...] = ()
    on_error: dict[ToolCode, str] = Field(default_factory=dict)
    max_attempts: int = Field(default=1, ge=1, le=3, strict=True)


class Plan(Record):
    plan_id: Identifier
    preserved_steps: dict[str, str] = Field(default_factory=dict)
    steps: tuple[PlanStep, ...] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def check(self) -> Self:
        validate_plan(self)
        return self


OUTPUT_FIELDS: dict[str, dict[str, type]] = {
    "search_flights": {"flights": list},
    "check_seat": {"flight.flight_id": str, "flight.fare.version": int},
    "select_candidate": {"flight_id": str, "fare_version": int},
    "book_seat": {"booking.booking_id": str, "booking.fare_snapshot.price_vnd": int},
    "get_booking": {"booking.booking_id": str, "booking.fare_snapshot.price_vnd": int},
    "get_payment": {"payment.payment_id": str},
    "pay": {"payment.payment_id": str},
    "cancel_booking": {"booking.booking_id": str},
}
INPUT_FIELDS: dict[str, dict[str, type]] = {
    "search_flights": {"origin": str, "destination": str, "departure_date": str},
    "check_seat": {"flight_id": str},
    "select_candidate": {"flights": list},
    "book_seat": {"flight_id": str, "expected_fare_version": int},
    "get_booking": {"booking_id": str},
    "get_payment": {"booking_id": str},
    "pay": {"booking_id": str, "expected_amount_vnd": int},
    "cancel_booking": {"booking_id": str},
}


def validate_plan(plan: Plan) -> None:
    available = dict(plan.preserved_steps)
    if not set(available.values()) <= OUTPUT_FIELDS.keys():
        raise ValueError("Unknown preserved operation")
    positions = {step.step_id: index for index, step in enumerate(plan.steps)}
    if len(positions) != len(plan.steps) or set(positions) & available.keys():
        raise ValueError("Duplicate plan step")
    for step in plan.steps:
        fields = INPUT_FIELDS.get(step.operation)
        if fields is None or fields.keys() != step.arguments.keys():
            raise ValueError("Unknown operation or incorrect argument names")
        if not set(step.depends_on) <= available.keys():
            raise ValueError("Dependencies must be earlier steps")
        for key, arg in step.arguments.items():
            if isinstance(arg, Reference):
                reference = arg.ref
                if reference.step_id not in step.depends_on:
                    raise ValueError("Referenced output requires an earlier dependency")
                if (
                    OUTPUT_FIELDS[available[reference.step_id]].get(reference.field)
                    is not fields[key]
                ):
                    raise ValueError("Invalid output field or type")
            elif type(arg) is not fields[key]:
                raise ValueError("Incorrect argument type")
        if any(
            positions.get(branch, -1) <= positions[step.step_id]
            for branch in step.on_error.values()
        ):
            raise ValueError("Error branches must target a later step")
        available[step.step_id] = step.operation


def bind_arguments(
    step: PlanStep, outputs: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    resolved: dict[str, Any] = {}
    for key, value in step.arguments.items():
        if isinstance(value, Reference):
            current: Any = outputs.get(value.ref.step_id)
            for component in value.ref.field.split("."):
                current = current.get(component) if isinstance(current, dict) else None
            if type(current) is not INPUT_FIELDS[step.operation][key]:
                raise ValueError("Referenced output is missing or has the wrong type")
            resolved[key] = current
        else:
            resolved[key] = value
    return resolved


def select_candidate(
    raw: list, request: BookingRequest, tried: set[str]
) -> Flight | None:
    candidates = rank_candidates(
        [Flight.model_validate(item) for item in raw if item["flight_id"] not in tried],
        request.constraints,
        request.preferred_airline,
    )
    return candidates[0] if candidates else None


def plan_rules() -> str:
    return (
        "Return only valid JSON matching the Plan schema.\n"
        "Rules:\n"
        "- Each step has step_id, operation, arguments, optional depends_on, optional on_error, optional max_attempts (1..3).\n"
        '- Reference an earlier step output with {"ref": {"step_id": "s1", "field": "field.path"}} and include that step_id in depends_on.\n'
        "- Only use operations and exact argument/output field names listed below. Every argument key for an operation is required.\n"
        "- on_error maps a ToolCode to the step_id of a LATER step in steps (never 'stop', 'abort', or an earlier step). Omit on_error or use {} if no fallback step exists.\n"
        "- Standard sequence: search_flights -> select_candidate -> book_seat -> pay.\n"
        f"Inputs: { {op: list(fields) for op, fields in INPUT_FIELDS.items()} }.\n"
        f"Allowed outputs: { {op: list(fields) for op, fields in OUTPUT_FIELDS.items()} }.\n"
        'Example structure: {"plan_id":"p1","steps":[{"step_id":"s1","operation":"search_flights","arguments":{"origin":"XXX","destination":"YYY","departure_date":"YYYY-MM-DD"}},{"step_id":"s2","operation":"select_candidate","depends_on":["s1"],"arguments":{"flights":{"ref":{"step_id":"s1","field":"flights"}}}}]}'
    )
