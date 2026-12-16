from typing import Any, Literal, Protocol

from pydantic import Field

from flight_agent.domain.models import Record


class ToolCall(Record):
    call_id: str
    name: str
    arguments: dict[str, Any]
    valid: bool = True


class Message(Record):
    role: Literal["system", "user", "assistant", "tool"]
    content: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None


class Usage(Record):
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


class ModelReply(Record):
    message: Message
    usage: Usage | None = None
    finish_reason: str | None = None
    metadata: dict[str, str] = Field(default_factory=dict)
    reasoning: str | None = None


class ModelPort(Protocol):
    def invoke(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]],
        *,
        schema: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> ModelReply: ...


class ModelError(RuntimeError):
    def __init__(self, category: str, retry_after: float | None = None):
        super().__init__(category)
        self.category = category
        self.retry_after = retry_after
