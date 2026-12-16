from typing import Literal

from flight_agent.domain.models import Record
from flight_agent.domain.tool_contracts import ToolCode, ToolResult
from flight_agent.harness.core import Harness
from flight_agent.llm.contracts import Message, ModelPort
from flight_agent.llm.parsing import extract_json_payload

MATERIAL_CODES = {
    ToolCode.PRICE_CHANGED,
    ToolCode.SEAT_UNAVAILABLE,
    ToolCode.HOLD_EXPIRED,
    ToolCode.NOT_FOUND,
    ToolCode.PERMANENT_ERROR,
    ToolCode.INVALID,
    ToolCode.MALFORMED_RESPONSE,
}


class Review(Record):
    action: Literal["continue", "replan", "review_now"]
    evidence_event: int | None = None
    reason: str = ""


def review(
    harness: Harness,
    model: ModelPort,
    history: list[Message],
    event: int,
    observation: ToolResult,
) -> bool:
    request = Message(
        role="user",
        content=(
            f"REVIEW event={event} code={observation.code.value}. "
            "Return JSON with action continue, review_now or replan and evidence_event and reason. "
            "Only change the plan when a materially related observed error makes it invalid."
        ),
    )
    reply = harness.invoke(
        model, [*history, request], [], schema=Review.model_json_schema()
    )
    try:
        decision = Review.model_validate_json(
            extract_json_payload(reply.message.content)
        )
    except ValueError:
        return False
    return (
        decision.action == "replan"
        and decision.evidence_event == event
        and bool(decision.reason.strip())
        and observation.code in MATERIAL_CODES
    )
