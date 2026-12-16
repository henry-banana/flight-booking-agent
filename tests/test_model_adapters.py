import json

import httpx
import pytest
from langchain_openai import ChatOpenAI
from openai import OpenAI
from pydantic import SecretStr

from flight_agent.configuration.models import LLMConfig, Profile
from flight_agent.llm.contracts import Message, ModelError
from flight_agent.llm.framework import FrameworkModel
from flight_agent.llm.native import OpenAICompatibleModel
from flight_agent.llm.retry import invoke_with_retry


@pytest.mark.parametrize("framework", [False, True])
def test_adapters_roundtrip_wire_format(framework):
    captured = []
    tool = {
        "name": "get_booking",
        "description": "Read an owned booking",
        "parameters": {
            "type": "object",
            "properties": {"booking_id": {"type": "string"}},
        },
    }
    cfg = LLMConfig(
        profile_name="fake",
        profile=Profile(
            provider_id="mock", model="mock", base_url="https://mock.invalid/v1"
        ),
        key=SecretStr("fake-test-key"),
        source="test",
    )
    response = {
        "id": "mock-completion",
        "created": 1,
        "object": "chat.completion",
        "model": "mock",
        "choices": [
            {
                "index": 0,
                "finish_reason": "tool_calls",
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call-123",
                            "type": "function",
                            "function": {
                                "name": "get_booking",
                                "arguments": '{"booking_id":"B01-B1"}',
                            },
                        },
                    ],
                },
            }
        ],
        "usage": {"prompt_tokens": 5, "completion_tokens": 9, "total_tokens": 14},
    }

    def handle(request):
        captured.append(json.loads(request.content))
        assert request.url == httpx.URL("https://mock.invalid/v1/chat/completions")
        assert request.headers["Authorization"] == "Bearer fake-test-key"
        return httpx.Response(200, json=response)

    attempts = []
    with httpx.Client(
        transport=httpx.MockTransport(handle), follow_redirects=False
    ) as http:
        if framework:
            provider = ChatOpenAI(
                model="mock",
                base_url="https://mock.invalid/v1",
                api_key=cfg.key,
                http_client=http,
                max_retries=0,
            )
            adapter = FrameworkModel(provider, lambda: attempts.append(1), cfg)
        else:
            provider = OpenAI(
                api_key="fake-test-key",
                base_url="https://mock.invalid/v1",
                http_client=http,
                max_retries=0,
            )
            adapter = OpenAICompatibleModel(cfg, lambda: attempts.append(1), provider)
        reply = adapter.invoke(
            [Message(role="user", content="Look up my booking")], [tool]
        )
        assert reply.message.tool_calls[0].call_id == "call-123"
        assert reply.usage and reply.usage.total_tokens == 14
        adapter.invoke(
            [
                reply.message,
                Message(role="tool", content="{}", tool_call_id="call-123"),
            ],
            [],
        )
        assert captured[-1]["messages"][-1]["tool_call_id"] == "call-123"
        assert len(attempts) == 2


def test_provider_retries_are_bounded(monkeypatch):
    monkeypatch.setattr("flight_agent.llm.retry.time.sleep", lambda _: None)
    attempts = []

    def fail(_):
        raise ModelError("rate_limit")

    with pytest.raises(ModelError, match="rate_limit"):
        invoke_with_retry(fail, 30, 2, lambda: attempts.append(1))
    assert len(attempts) == 3
    attempts.clear()

    def stop(_):
        raise ModelError("quota")

    with pytest.raises(ModelError, match="quota"):
        invoke_with_retry(stop, 30, 2, lambda: attempts.append(1))
    assert len(attempts) == 1
