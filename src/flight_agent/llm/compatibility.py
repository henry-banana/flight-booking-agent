from typing import Any

from pydantic import BaseModel, StrictBool, ValidationError

from flight_agent.configuration.models import LLMConfig

from .contracts import Message, ModelError, ModelPort
from .parsing import extract_json_payload


class CapabilityAnswer(BaseModel):
    ok: StrictBool


def probe(model: ModelPort) -> dict[str, Any]:
    probe_tool = {
        "name": "probe_echo",
        "description": "Return the given value",
        "parameters": {
            "type": "object",
            "properties": {"value": {"type": "string"}},
            "required": ["value"],
        },
    }
    first = Message(
        role="user", content="Call probe_echo exactly once with value 'roundtrip'."
    )
    reply = model.invoke([first], [probe_tool])
    calls = reply.message.tool_calls
    if (
        len(calls) != 1
        or not calls[0].valid
        or calls[0].name != "probe_echo"
        or calls[0].arguments != {"value": "roundtrip"}
    ):
        raise ModelError("native_tool_call_unverified")
    tool_result = Message(
        role="tool", tool_call_id=calls[0].call_id, content='{"value":"roundtrip"}'
    )
    last = Message(
        role="user",
        content='If the tool result has value roundtrip, return only {"ok":true} as JSON.',
    )
    structured = model.invoke(
        [first, reply.message, tool_result, last],
        [],
        schema=CapabilityAnswer.model_json_schema(),
    )
    try:
        parsed = CapabilityAnswer.model_validate_json(
            extract_json_payload(structured.message.content)
        )
    except ValidationError:
        raise ModelError("structured_output_unverified") from None
    if not parsed.ok:
        raise ModelError("structured_tool_roundtrip_unverified")
    return {
        "tool_roundtrip": True,
        "structured_output": True,
        "provider": structured.metadata,
        "usage": structured.usage.model_dump() if structured.usage else None,
        "probe_has_usage": reply.usage is not None,
    }


def check_compatibility(config: LLMConfig) -> dict[str, Any]:
    from .framework import FrameworkModel
    from .native import OpenAICompatibleModel

    attempts = 0

    def count() -> None:
        nonlocal attempts
        attempts += 1

    native_model = OpenAICompatibleModel(config, count)
    try:
        native = probe(native_model)
    finally:
        native_model.close()
    framework_model = FrameworkModel.from_config(config, count)
    try:
        framework = probe(framework_model)
    finally:
        framework_model.close()
    return {
        "config": config.public(),
        "native": native,
        "framework": framework,
        "provider_attempts": attempts,
    }
