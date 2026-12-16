import json
from typing import Any

from flight_agent.domain.models import BookingRequest, Flight, rank_candidates
from flight_agent.domain.planning import OutputRef, Plan, PlanStep, Reference
from flight_agent.domain.tool_contracts import ToolCode, ToolResult

from .contracts import Message, ModelReply, ToolCall


def _ref(step_id: str, field: str) -> Reference:
    return Reference(ref=OutputRef(step_id=step_id, field=field))


def demo_plan(request: BookingRequest, revision: int) -> Plan:
    suffix = f"r{revision}-"
    search_id = suffix + "search"
    steps = [
        PlanStep(
            step_id=search_id,
            operation="search_flights",
            arguments={
                "origin": request.constraints.origin,
                "destination": request.constraints.destination,
                "departure_date": request.constraints.departure_date.isoformat(),
            },
            max_attempts=3,
        )
    ]
    for candidate in range(3):
        select_id = f"{suffix}select{candidate}"
        hold_id = f"{suffix}hold{candidate}"
        subsequent = f"{suffix}select{candidate + 1}"
        branch = (
            {
                code: subsequent
                for code in (
                    ToolCode.SEAT_UNAVAILABLE,
                    ToolCode.PRICE_CHANGED,
                    ToolCode.DENIED,
                )
            }
            if candidate < 2
            else {}
        )
        steps.extend(
            [
                PlanStep(
                    step_id=select_id,
                    operation="select_candidate",
                    depends_on=(search_id,),
                    arguments={"flights": _ref(search_id, "flights")},
                ),
                PlanStep(
                    step_id=hold_id,
                    operation="book_seat",
                    depends_on=(select_id,),
                    arguments={
                        "flight_id": _ref(select_id, "flight_id"),
                        "expected_fare_version": _ref(select_id, "fare_version"),
                    },
                    on_error=branch,
                    max_attempts=2,
                ),
                PlanStep(
                    step_id=f"{suffix}pay{candidate}",
                    operation="pay",
                    depends_on=(hold_id,),
                    arguments={
                        "booking_id": _ref(hold_id, "booking.booking_id"),
                        "expected_amount_vnd": _ref(
                            hold_id, "booking.fare_snapshot.price_vnd"
                        ),
                    },
                    max_attempts=3,
                ),
            ]
        )
    return Plan(plan_id=f"offline-{revision}", steps=tuple(steps))


class OfflineBrain:
    """Deterministic policy for offline demos. Reads only visible inputs and observations."""

    def __init__(self) -> None:
        self.counter = 0

    def reply(self, messages: list[Message]) -> ModelReply:
        request = BookingRequest.model_validate_json(
            next(
                message.content.split("\n", 1)[1]
                for message in messages
                if message.content.startswith("REQUEST\n")
            )
        )
        tail = messages[-1].content
        if tail.startswith("REVIEW"):
            return self._text('{"action":"continue"}')
        if tail.startswith(("PLAN", "Repair plan")):
            instruction = next(
                message.content
                for message in reversed(messages)
                if message.content.startswith("PLAN")
            )
            revision = int(instruction.splitlines()[0].split("=")[1])
            preserved = next(
                (
                    message.content
                    for message in reversed(messages)
                    if message.content.startswith("PRESERVED\n")
                ),
                None,
            )
            if preserved:
                held = json.loads(preserved.split("\n", 1)[1])
                step_id = next(iter(held))
                plan = Plan(
                    plan_id=f"offline-held-{revision}",
                    preserved_steps={step_id: "book_seat"},
                    steps=(
                        PlanStep(
                            step_id=f"r{revision}-pay-preserved",
                            operation="pay",
                            depends_on=(step_id,),
                            arguments={
                                "booking_id": _ref(step_id, "booking.booking_id"),
                                "expected_amount_vnd": _ref(
                                    step_id, "booking.fare_snapshot.price_vnd"
                                ),
                            },
                            max_attempts=2,
                        ),
                    ),
                )
                return self._text(plan.model_dump_json())
            return self._text(demo_plan(request, revision).model_dump_json())
        calls = {
            call.call_id: call for message in messages for call in message.tool_calls
        }
        observed = [
            (
                calls[message.tool_call_id],
                ToolResult.model_validate_json(message.content),
            )
            for message in messages
            if message.role == "tool" and message.tool_call_id in calls
        ]
        if observed:
            last_call, last_reply = observed[-1]
            if (
                last_reply.code.retryable
                and sum(
                    call.name == last_call.name and reply.code.retryable
                    for call, reply in observed
                )
                <= 2
            ):
                return self._tool(last_call.name, last_call.arguments)
        for call, reply in reversed(observed):
            if call.name == "book_seat" and reply.code == ToolCode.OK:
                booking = reply.data["booking"]
                if all(
                    prev.name != "pay"
                    or prev.arguments.get("booking_id") != booking["booking_id"]
                    or outcome.code != ToolCode.HOLD_EXPIRED
                    for prev, outcome in observed
                ):
                    return self._tool(
                        "pay",
                        {
                            "booking_id": booking["booking_id"],
                            "expected_amount_vnd": booking["fare_snapshot"][
                                "price_vnd"
                            ],
                        },
                    )
        searches = [
            reply
            for call, reply in observed
            if call.name == "search_flights" and reply.code == ToolCode.OK
        ]
        if not searches:
            values = request.constraints.model_dump(mode="json")
            return self._tool(
                "search_flights",
                {
                    key: values[key]
                    for key in ("origin", "destination", "departure_date")
                },
            )
        candidates = rank_candidates(
            [Flight.model_validate(item) for item in searches[-1].data["flights"]],
            request.constraints,
            request.preferred_airline,
        )
        rejected = {
            call.arguments.get("flight_id")
            for call, reply in observed
            if call.name in {"book_seat", "check_seat"} and reply.code != ToolCode.OK
        }
        checks = {
            call.arguments.get("flight_id"): reply
            for call, reply in observed
            if call.name == "check_seat"
        }
        if any(
            reply.code == ToolCode.HOLD_EXPIRED
            for call, reply in observed
            if call.name == "pay"
        ):
            paid_ids = {
                call.arguments.get("booking_id")
                for call, reply in observed
                if call.name == "pay" and reply.code == ToolCode.HOLD_EXPIRED
            }
            rejected.update(
                reply.data["booking"]["flight_id"]
                for call, reply in observed
                if call.name == "book_seat"
                and reply.code == ToolCode.OK
                and reply.data["booking"]["booking_id"] in paid_ids
            )
        for flight in candidates:
            if flight.flight_id in rejected:
                continue
            checked = checks.get(flight.flight_id)
            if checked is None:
                return self._tool("check_seat", {"flight_id": flight.flight_id})
            current = Flight.model_validate(checked.data["flight"])
            if rank_candidates(
                [current], request.constraints, request.preferred_airline
            ):
                return self._tool(
                    "book_seat",
                    {
                        "flight_id": current.flight_id,
                        "expected_fare_version": current.fare.version,
                    },
                )
        return self._text("No usable candidate was observed.")

    @staticmethod
    def _text(text: str) -> ModelReply:
        return ModelReply(message=Message(role="assistant", content=text))

    def _tool(self, name: str, args: dict[str, Any]) -> ModelReply:
        self.counter += 1
        return ModelReply(
            message=Message(
                role="assistant",
                tool_calls=(
                    ToolCall(
                        call_id=f"offline-{self.counter}",
                        name=name,
                        arguments=args,
                    ),
                ),
            )
        )


class OfflineModel:
    def __init__(self, brain: OfflineBrain, on_attempt):
        self.brain = brain
        self.on_attempt = on_attempt

    def invoke(self, messages, tools, *, schema=None, timeout=None) -> ModelReply:
        self.on_attempt()
        return self.brain.reply(messages)
