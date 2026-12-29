"""Exercise the real SDK wire adapter without external requests or credentials."""

import json

import httpx
import pytest
from langchain_core.messages import HumanMessage, ToolMessage
from pydantic import ValidationError

from langgraph_fin_agent.config import Settings
from langgraph_fin_agent.graph import RouteResponse, create_model
from langgraph_fin_agent.providers import nvidia


def test_only_nemotron_or_explicit_mock_is_accepted():
    assert Settings().llm_provider == "nvidia"
    assert Settings().rag_embedding == "mock"
    with pytest.raises(ValidationError):
        Settings(llm_provider="openai")
    with pytest.raises(ValidationError):
        Settings(model="another-model")
    with pytest.raises(ValidationError):
        Settings(model="moonshotai/kimi-k3.1-pro")


def test_no_credential_or_provider_fallback(monkeypatch):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "unused-synthetic-key")
    with pytest.raises(ValueError, match="NVIDIA_API_KEY"):
        create_model(Settings())
    assert create_model(Settings(llm_provider="mock")) is not None


@pytest.mark.parametrize("next_agent", ["News_Sentiment_Agent", "Financial_Data_Agent"])
async def test_nvidia_wire_routing_and_worker_tools(monkeypatch, next_agent):
    requests = []

    def respond(request):
        requests.append(request)
        payload = json.loads(request.content)
        name = payload["tools"][0]["function"]["name"] if "tools" in payload else None
        message = {"role": "assistant", "content": "Research response"}
        if name:
            message.update(
                content=None,
                tool_calls=[
                    {
                        "id": "synthetic-call",
                        "type": "function",
                        "function": {
                            "name": name,
                            "arguments": json.dumps(
                                {"next": next_agent}
                                if name == "RouteResponse"
                                else {"symbol": "DEMO"}
                            ),
                        },
                    }
                ],
            )
        return httpx.Response(
            200,
            json={
                "id": "synthetic-response",
                "object": "chat.completion",
                "created": 0,
                "model": "nvidia/nemotron-3.5-super-vl-120b-a12b",
                "choices": [
                    {
                        "index": 0,
                        "message": message,
                        "finish_reason": "tool_calls" if name else "stop",
                    }
                ],
            },
        )

    monkeypatch.setenv("NVIDIA_API_KEY", "synthetic-nvidia-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://unused.invalid/v1")
    adapter = nvidia.NvidiaChatModel
    transport = httpx.MockTransport(respond)
    with httpx.Client(transport=transport) as client:
        async with httpx.AsyncClient(transport=transport) as async_client:
            monkeypatch.setattr(
                nvidia,
                "NvidiaChatModel",
                lambda **kwargs: adapter(
                    **kwargs, http_client=client, http_async_client=async_client
                ),
            )
            model = create_model(Settings())
            route = await model.with_structured_output(RouteResponse).ainvoke(
                "Choose a route"
            )
            assert route.next == next_agent
            tool = {
                "type": "function",
                "function": {
                    "name": "quote",
                    "description": "Read quote",
                    "parameters": {
                        "type": "object",
                        "properties": {"symbol": {"type": "string"}},
                    },
                },
            }
            result = await model.bind_tools([tool]).ainvoke("Read DEMO")
            assert result.tool_calls[0]["args"] == {"symbol": "DEMO"}
            final = await model.ainvoke(
                [
                    HumanMessage("Read DEMO"),
                    result,
                    ToolMessage("Synthetic quote", tool_call_id="synthetic-call"),
                ]
            )
            assert final.content == "Research response"
            assert model.max_retries == 0
    for request in requests:
        assert (
            str(request.url) == "https://integrate.api.nvidia.com/v1/chat/completions"
        )
        assert request.headers["authorization"] == "Bearer synthetic-nvidia-key"
        body = json.loads(request.content)
        assert body["model"] == "nvidia/nemotron-3.5-super-vl-120b-a12b"
        assert body["max_tokens"] == (1024 if "tool_choice" in body else 16384)
        assert "reasoning_effort" not in body
        assert body["seed"] == 42 and body["temperature"] == 1
        assert body["top_p"] == 0.95
        assert body["chat_template_kwargs"] == {
            "enable_thinking": "tool_choice" not in body
        }
        assert "max_completion_tokens" not in body
        assert "response_format" not in body
    structured = json.loads(requests[0].content)
    assert structured["tool_choice"]["function"]["name"] == "RouteResponse"
    assert structured["parallel_tool_calls"] is False
    assert json.loads(requests[1].content)["parallel_tool_calls"] is True


async def test_provider_error_is_not_retried_or_substituted(monkeypatch):
    calls = []

    def reject(request):
        calls.append(str(request.url))
        return httpx.Response(401, json={"error": {"message": "Invalid synthetic key"}})

    monkeypatch.setenv("NVIDIA_API_KEY", "synthetic-nvidia-key")
    adapter = nvidia.NvidiaChatModel
    async with httpx.AsyncClient(transport=httpx.MockTransport(reject)) as client:
        monkeypatch.setattr(
            nvidia,
            "NvidiaChatModel",
            lambda **kwargs: adapter(**kwargs, http_async_client=client),
        )
        import openai

        with pytest.raises(openai.AuthenticationError):
            await create_model(Settings()).ainvoke("Hello")
    assert calls == ["https://integrate.api.nvidia.com/v1/chat/completions"]
