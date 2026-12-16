import json
from collections.abc import Callable, Sequence
from typing import Any

import httpx
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_openai import ChatOpenAI

from flight_agent.configuration.models import LLMConfig

from .contracts import Message, ModelReply, ToolCall, Usage
from .parsing import split_thinking
from .retry import invoke_with_retry


def framework_messages(messages: list[Message]) -> list[BaseMessage]:
    converted: list[BaseMessage] = []
    for message in messages:
        if message.role == "assistant":
            converted.append(
                AIMessage(
                    content=message.content,
                    tool_calls=[
                        {
                            "name": call.name,
                            "args": call.arguments,
                            "id": call.call_id,
                            "type": "tool_call",
                        }
                        for call in message.tool_calls
                    ],
                )
            )
        elif message.role == "tool":
            converted.append(
                ToolMessage(
                    content=message.content,
                    tool_call_id=message.tool_call_id or "unknown",
                )
            )
        else:
            cls = SystemMessage if message.role == "system" else HumanMessage
            converted.append(cls(content=message.content))
    return converted


class FrameworkModel:
    def __init__(
        self,
        model: BaseChatModel,
        on_attempt: Callable[[], None],
        config: LLMConfig | None = None,
        on_retry: Callable[[int, int, float, str], Any] | None = None,
    ):
        self.model = model
        self.config = config
        self.on_attempt = on_attempt
        self.on_retry = on_retry
        self._client: httpx.Client | None = None

    @classmethod
    def from_config(
        cls,
        config: LLMConfig,
        on_attempt: Callable[[], None],
        on_retry: Callable[[int, int, float, str], Any] | None = None,
    ) -> "FrameworkModel":
        p = config.profile
        transport = httpx.Client(follow_redirects=False)
        model = ChatOpenAI(
            model=p.model,
            api_key=config.key,
            base_url=p.canonical_url(),
            temperature=p.temperature,
            max_completion_tokens=p.max_output_tokens,
            max_retries=0,
            timeout=p.timeout_seconds,
            http_client=transport,
        )
        adapter = cls(model, on_attempt, config, on_retry)
        adapter._client = transport
        return adapter

    def close(self) -> None:
        if self._client is not None:
            self._client.close()

    def invoke(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]],
        *,
        schema: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> ModelReply:
        kwargs: dict[str, Any] = {}
        if tools:
            kwargs["tools"] = [{"type": "function", "function": tool} for tool in tools]
        if schema and self.config and self.config.profile.schema_mode == "native":
            kwargs["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "agent_decision",
                    "schema": schema,
                    "strict": False,
                },
            }
        inputs = framework_messages(messages)
        budget = self.config.profile.timeout_seconds if self.config else 30.0
        if self.config:
            reply = invoke_with_retry(
                lambda remaining: self.model.invoke(
                    inputs, timeout=remaining, **kwargs
                ),
                min(timeout or budget, budget),
                self.config.profile.max_retries,
                self.on_attempt,
                self.on_retry,
            )
        else:
            self.on_attempt()
            reply = self.model.invoke(inputs, **kwargs)
        if not isinstance(reply, AIMessage):
            raise TypeError("Expected AIMessage")
        calls = [
            ToolCall(
                call_id=call.get("id") or f"call-{i}",
                name=call["name"],
                arguments=call["args"],
            )
            for i, call in enumerate(reply.tool_calls)
        ]
        calls.extend(
            ToolCall(
                call_id=call.get("id") or f"invalid-{i}",
                name=call.get("name") or "",
                arguments={},
                valid=False,
            )
            for i, call in enumerate(reply.invalid_tool_calls)
        )
        raw_content = (
            reply.content
            if isinstance(reply.content, str)
            else json.dumps(reply.content)
        )
        inline_thought, _ = split_thinking(raw_content)
        extra_reasoning = reply.additional_kwargs.get(
            "reasoning_content"
        ) or reply.additional_kwargs.get("reasoning")
        reasoning = (
            extra_reasoning.strip()
            if isinstance(extra_reasoning, str) and extra_reasoning.strip()
            else inline_thought
        )
        usage = reply.usage_metadata
        return ModelReply(
            message=Message(
                role="assistant",
                content=raw_content,
                tool_calls=tuple(calls),
            ),
            usage=Usage(
                input_tokens=usage["input_tokens"],
                output_tokens=usage["output_tokens"],
                total_tokens=usage["total_tokens"],
            )
            if usage is not None
            else None,
            finish_reason=reply.response_metadata.get("finish_reason"),
            metadata={
                k: v
                for k, v in reply.response_metadata.items()
                if k in {"model_name", "system_fingerprint"} and isinstance(v, str)
            },
            reasoning=reasoning,
        )


class ScriptedChatModel(BaseChatModel):
    """Framework-native deterministic double that still runs the real graph."""

    respond: Callable[[Sequence[BaseMessage]], ModelReply]

    @property
    def _llm_type(self) -> str:
        return "scripted-flight-agent"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        reply = self.respond(messages)
        message = AIMessage(
            content=reply.message.content,
            tool_calls=[
                {
                    "name": call.name,
                    "args": call.arguments,
                    "id": call.call_id,
                    "type": "tool_call",
                }
                for call in reply.message.tool_calls
                if call.valid
            ],
            invalid_tool_calls=[
                {"name": call.name, "args": "", "id": call.call_id, "error": "invalid"}
                for call in reply.message.tool_calls
                if not call.valid
            ],
            response_metadata={"finish_reason": reply.finish_reason},
        )
        return ChatResult(generations=[ChatGeneration(message=message)])
