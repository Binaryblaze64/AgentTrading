"""NVIDIA Nemotron chat adapter using the existing compatible transport."""

import os

from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from ..config import Settings

NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"


class NvidiaChatModel(ChatOpenAI):
    """Use documented chat/tools parameters, with local schema validation."""

    def _get_request_payload(self, input_, *, stop=None, **kwargs):
        payload = super()._get_request_payload(input_, stop=stop, **kwargs)
        # This SDK normalizes max_tokens to OpenAI's newer spelling. NVIDIA's
        # NVIDIA endpoint documents max_tokens instead.
        if "max_completion_tokens" in payload:
            payload["max_tokens"] = payload.pop("max_completion_tokens")
        return payload

    def with_structured_output(self, schema=None, *, include_raw=False, **kwargs):
        method = kwargs.pop("method", "function_calling")
        if method != "function_calling":
            raise ValueError("NVIDIA structured output requires function_calling")
        if getattr(schema, "__name__", None) == "RouteResponse":
            # Routing is a short enum selection, not an analytical report.
            kwargs.setdefault("max_tokens", 1024)
            kwargs.setdefault(
                "extra_body", {"chat_template_kwargs": {"enable_thinking": False}}
            )
        return super().with_structured_output(
            schema, method=method, include_raw=include_raw, **kwargs
        )


def create_nvidia_model(settings: Settings):
    key = os.getenv("NVIDIA_API_KEY", "").strip()
    if not key:
        raise ValueError("Set NVIDIA_API_KEY in the server environment")
    return NvidiaChatModel(
        model=settings.model,
        api_key=SecretStr(key),
        base_url=NVIDIA_BASE_URL,
        organization=None,
        timeout=settings.node_timeout,
        max_retries=0,
        max_tokens=16384,
        seed=42,
        temperature=1,
        top_p=0.95,
        model_kwargs={"parallel_tool_calls": True},
        extra_body={"chat_template_kwargs": {"enable_thinking": True}},
        use_responses_api=False,
        streaming=False,
        stream_usage=False,
    )
