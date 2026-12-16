from collections import deque
from collections.abc import Iterable
from typing import Any

from .contracts import Message, ModelError, ModelReply


class ScriptedModel:
    def __init__(self, replies: Iterable[ModelReply | ModelError]):
        self._replies = deque(replies)
        self.inputs: list[tuple[Message, ...]] = []

    def invoke(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]],
        *,
        schema: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> ModelReply:
        self.inputs.append(tuple(messages))
        if not self._replies:
            raise ModelError("script_exhausted")
        step = self._replies.popleft()
        if isinstance(step, ModelError):
            raise step
        return step
