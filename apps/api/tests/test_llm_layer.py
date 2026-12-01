from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest
from esa.config import Settings, get_settings
from esa.llm import (
    AnthropicLLMClient,
    OpenAICompatibleLLMClient,
    get_llm_client,
    model_for_role,
    set_test_llm_client,
)
from esa.llm.pricing import compute_cost_usd
from pydantic import BaseModel, ValidationError


class _SampleOut(BaseModel):
    answer: str
    count: int


def test_openai_compatible_client_retries_and_accounts_tokens() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.url.path == "/v1/chat/completions"
        if calls == 1:
            return httpx.Response(429, json={"error": "rate_limited"})
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps({"answer": "ok", "count": 3})}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 30},
            },
        )

    transport = httpx.MockTransport(handler)
    client = OpenAICompatibleLLMClient(
        api_key="test-key",
        base_url="https://mock.openai.local/v1",
        transport=transport,
    )
    out, tin, tout = asyncio.run(
        client.complete_json(
            model="gpt-4o-mini",
            system_prompt="sys",
            user_prompt="usr",
            schema=_SampleOut,
        )
    )
    assert out.answer == "ok"
    assert out.count == 3
    assert tin == 120
    assert tout == 30
    assert calls == 2


def test_anthropic_client_tool_use_structured_output_and_retry() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.url.path == "/v1/messages"
        assert request.headers["x-api-key"] == "ant-key"
        if calls == 1:
            return httpx.Response(529, json={"error": "overloaded"})
        return httpx.Response(
            200,
            json={
                "content": [
                    {
                        "type": "tool_use",
                        "name": "_SampleOut",
                        "input": {"answer": "claude-ok", "count": 7},
                    }
                ],
                "usage": {"input_tokens": 200, "output_tokens": 45},
            },
        )

    transport = httpx.MockTransport(handler)
    client = AnthropicLLMClient(
        api_key="ant-key",
        base_url="https://mock.anthropic.local",
        transport=transport,
    )
    out, tin, tout = asyncio.run(
        client.complete_json(
            model="claude-3-5-sonnet-latest",
            system_prompt="sys",
            user_prompt="usr",
            schema=_SampleOut,
        )
    )
    assert out.answer == "claude-ok"
    assert out.count == 7
    assert tin == 200
    assert tout == 45
    assert calls == 2


def test_pricing_computation() -> None:
    cost = compute_cost_usd("gpt-4o-mini", tokens_in=1_000_000, tokens_out=1_000_000)
    assert cost == pytest.approx(0.75)
    free_cost = compute_cost_usd("qwen2.5:7b", tokens_in=50_000, tokens_out=10_000)
    assert free_cost == 0.0


@pytest.mark.parametrize("env_name", ["dev", "prod"])
def test_non_test_env_rejects_stub_provider(env_name: str) -> None:
    kwargs: dict[str, Any] = {
        "esa_env": env_name,
        "esa_llm_provider": "stub",
        "esa_llm_api_key": "",
        "esa_jwt_secret": "a" * 32,
        "s3_access_key": "prod-key",
        "s3_secret_key": "prod-secret",
        "esa_cors_origins": "https://app.esa.example",
    }
    with pytest.raises(ValidationError):
        Settings(**kwargs)


def test_get_llm_client_rejects_stub_when_no_test_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_test_llm_client(None)
    monkeypatch.setenv("ESA_LLM_PROVIDER", "stub")
    monkeypatch.setenv("ESA_LLM_API_KEY", "")
    get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="No real LLM provider configured"):
            get_llm_client()
    finally:
        from tests.support.fake_llm import FakeLLMClient

        get_settings.cache_clear()
        set_test_llm_client(FakeLLMClient())


def test_model_for_role_respects_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ESA_MODEL_ANALYST", "qwen2.5:7b")
    get_settings.cache_clear()
    try:
        assert model_for_role("analyst") == "qwen2.5:7b"
    finally:
        get_settings.cache_clear()
