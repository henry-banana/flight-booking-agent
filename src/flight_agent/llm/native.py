import json
from collections.abc import Callable
from typing import Any

import httpx
from openai import OpenAI

from flight_agent.configuration.models import LLMConfig

from .contracts import Message, ModelReply, ToolCall, Usage
from .parsing import split_thinking
from .retry import invoke_with_retry


def interpret_call(call_id: str, name: str, arguments: str) -> ToolCall:
    try:
        parsed = json.loads(arguments)
    except ValueError:
        parsed = None
    return ToolCall(
        call_id=call_id,
        name=name,
        arguments=parsed if isinstance(parsed, dict) else {},
        valid=isinstance(parsed, dict),
    )


class OpenAICompatibleModel:
    def __init__(
        self,
        config: LLMConfig,
        on_attempt: Callable[[], None],
        client: Any = None,
        on_retry: Callable[[int, int, float, str], Any] | None = None,
    ):
        self.config = config
        self.on_attempt = on_attempt
        self.on_retry = on_retry
        self.client = client or OpenAI(
            api_key=config.key.get_secret_value(),
            base_url=config.profile.canonical_url(),
            max_retries=0,
            http_client=httpx.Client(follow_redirects=False),
        )

    def close(self) -> None:
        self.client.close()

    def invoke(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]],
        *,
        schema: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> ModelReply:
        settings = self.config.profile
        payload: list[dict[str, Any]] = []
        for message in messages:
            entry: dict[str, Any] = {"role": message.role, "content": message.content}
            if message.tool_call_id:
                entry["tool_call_id"] = message.tool_call_id
            if message.tool_calls:
                entry["tool_calls"] = [
                    {
                        "id": call.call_id,
                        "type": "function",
                        "function": {
                            "name": call.name,
                            "arguments": json.dumps(call.arguments),
                        },
                    }
                    for call in message.tool_calls
                ]
            payload.append(entry)
        kwargs: dict[str, Any] = {
            "model": settings.model,
            "messages": payload,
            "max_tokens": settings.max_output_tokens,
        }
        if settings.temperature is not None:
            kwargs["temperature"] = settings.temperature
        if tools:
            kwargs["tools"] = [{"type": "function", "function": tool} for tool in tools]
        if schema and settings.schema_mode == "native":
            kwargs["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "agent_decision",
                    "schema": schema,
                    "strict": False,
                },
            }
        response = invoke_with_retry(
            lambda seconds: self.client.chat.completions.create(
                timeout=seconds, **kwargs
            ),
            min(timeout or settings.timeout_seconds, settings.timeout_seconds),
            settings.max_retries,
            self.on_attempt,
            self.on_retry,
        )
        primary = response.choices[0]
        usage = response.usage
        raw_content = primary.message.content or ""
        inline_thought, _ = split_thinking(raw_content)
        raw_reasoning = getattr(primary.message, "reasoning_content", None) or getattr(
            primary.message, "reasoning", None
        )
        reasoning = (
            raw_reasoning.strip()
            if isinstance(raw_reasoning, str) and raw_reasoning.strip()
            else inline_thought
        )
        return ModelReply(
            message=Message(
                role="assistant",
                content=raw_content,
                tool_calls=tuple(
                    interpret_call(call.id, call.function.name, call.function.arguments)
                    for call in (primary.message.tool_calls or [])
                    if call.type == "function"
                ),
            ),
            usage=Usage(
                input_tokens=usage.prompt_tokens,
                output_tokens=usage.completion_tokens,
                total_tokens=usage.total_tokens,
            )
            if usage
            else None,
            finish_reason=primary.finish_reason,
            metadata={
                key: value
                for key, value in {
                    "model": getattr(response, "model", None),
                    "fingerprint": getattr(response, "system_fingerprint", None),
                }.items()
                if isinstance(value, str)
            },
            reasoning=reasoning,
        )
