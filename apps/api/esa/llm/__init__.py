from __future__ import annotations

import asyncio
import json
import random
from typing import Any, Literal, Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from esa.config import get_settings

T = TypeVar("T", bound=BaseModel)

_RETRYABLE_STATUS = {429, 500, 502, 503, 504, 529}
_test_client_override: LLMClient | None = None


class LLMClient(Protocol):
    async def complete_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, int, int]:
        """Return (parsed_model, tokens_in, tokens_out)."""
        ...


def _backoff_delay(attempt: int) -> float:
    return float(0.5 * (2**attempt)) + random.uniform(0.0, 0.25)


async def _post_with_retry(
    client: httpx.AsyncClient,
    url: str,
    *,
    headers: dict[str, str],
    payload: dict[str, Any],
    max_retries: int = 3,
) -> httpx.Response:
    last_exc: Exception | None = None
    for attempt in range(max_retries):
        try:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code in _RETRYABLE_STATUS and attempt < max_retries - 1:
                await asyncio.sleep(_backoff_delay(attempt))
                continue
            resp.raise_for_status()
            return resp
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            if attempt < max_retries - 1:
                await asyncio.sleep(_backoff_delay(attempt))
                continue
            raise
    if last_exc is not None:
        raise last_exc
    raise RuntimeError("LLM request failed after retries")


class OpenAICompatibleLLMClient:
    """HTTP JSON-schema / JSON-mode client for OpenAI-compatible endpoints."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        timeout_s: float = 45.0,
        max_retries: int = 3,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout_s = timeout_s
        self._max_retries = max_retries
        self._transport = transport

    async def complete_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, int, int]:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        last_err: Exception | None = None
        client_kwargs: dict[str, Any] = {"timeout": self._timeout_s}
        if self._transport is not None:
            client_kwargs["transport"] = self._transport

        async with httpx.AsyncClient(**client_kwargs) as client:
            use_schema_mode = True
            for attempt in range(2):
                response_format: dict[str, Any] = (
                    {
                        "type": "json_schema",
                        "json_schema": {
                            "name": schema.__name__,
                            "schema": schema.model_json_schema(),
                            "strict": False,
                        },
                    }
                    if use_schema_mode
                    else {"type": "json_object"}
                )
                payload = {
                    "model": model or "gpt-4o-mini",
                    "messages": messages,
                    "response_format": response_format,
                    "temperature": 0,
                }
                try:
                    resp = await _post_with_retry(
                        client,
                        f"{self._base_url}/chat/completions",
                        headers={"Authorization": f"Bearer {self._api_key}"},
                        payload=payload,
                        max_retries=self._max_retries,
                    )
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code == 400 and use_schema_mode:
                        use_schema_mode = False
                        payload["response_format"] = {"type": "json_object"}
                        resp = await _post_with_retry(
                            client,
                            f"{self._base_url}/chat/completions",
                            headers={"Authorization": f"Bearer {self._api_key}"},
                            payload=payload,
                            max_retries=self._max_retries,
                        )
                    else:
                        raise

                body = resp.json()
                raw = body["choices"][0]["message"]["content"]
                usage = body.get("usage", {})
                tin = int(usage.get("prompt_tokens", 0))
                tout = int(usage.get("completion_tokens", 0))
                try:
                    return schema.model_validate_json(raw), tin, tout
                except ValidationError as exc:
                    last_err = exc
                    if attempt == 0:
                        messages.append({"role": "assistant", "content": raw})
                        messages.append(
                            {
                                "role": "user",
                                "content": f"Validation error: {exc}. Return valid JSON only.",
                            }
                        )
        raise ValueError(f"LLM JSON validation failed: {last_err}")


class AnthropicLLMClient:
    """Anthropic Messages API client using tool_use for JSON-schema structured output."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.anthropic.com",
        timeout_s: float = 45.0,
        max_retries: int = 3,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout_s = timeout_s
        self._max_retries = max_retries
        self._transport = transport

    async def complete_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
    ) -> tuple[T, int, int]:
        messages: list[dict[str, Any]] = [{"role": "user", "content": user_prompt}]
        tool_name = schema.__name__
        tools = [
            {
                "name": tool_name,
                "description": "Return structured JSON matching the required schema.",
                "input_schema": schema.model_json_schema(),
            }
        ]
        last_err: Exception | None = None
        client_kwargs: dict[str, Any] = {"timeout": self._timeout_s}
        if self._transport is not None:
            client_kwargs["transport"] = self._transport

        async with httpx.AsyncClient(**client_kwargs) as client:
            for attempt in range(2):
                payload = {
                    "model": model or "claude-3-5-sonnet-latest",
                    "max_tokens": 4096,
                    "system": system_prompt,
                    "messages": messages,
                    "tools": tools,
                    "tool_choice": {"type": "tool", "name": tool_name},
                    "temperature": 0,
                }
                resp = await _post_with_retry(
                    client,
                    f"{self._base_url}/v1/messages",
                    headers={
                        "x-api-key": self._api_key,
                        "anthropic-version": "2023-06-01",
                    },
                    payload=payload,
                    max_retries=self._max_retries,
                )
                body = resp.json()
                usage = body.get("usage", {})
                tin = int(usage.get("input_tokens", 0))
                tout = int(usage.get("output_tokens", 0))

                tool_input: Any = None
                for block in body.get("content", []):
                    if block.get("type") == "tool_use" and block.get("name") == tool_name:
                        tool_input = block.get("input")
                        break
                if tool_input is None:
                    text_parts = [
                        b.get("text", "")
                        for b in body.get("content", [])
                        if b.get("type") == "text"
                    ]
                    raw_text = "".join(text_parts).strip()
                    try:
                        tool_input = json.loads(raw_text)
                    except json.JSONDecodeError as exc:
                        last_err = exc
                        if attempt == 0:
                            messages.append({"role": "assistant", "content": raw_text})
                            messages.append(
                                {
                                    "role": "user",
                                    "content": f"Return valid JSON via {tool_name} tool only.",
                                }
                            )
                            continue
                        raise ValueError(f"Anthropic JSON parse failed: {last_err}") from exc

                try:
                    return schema.model_validate(tool_input), tin, tout
                except ValidationError as exc:
                    last_err = exc
                    if attempt == 0:
                        messages.append(
                            {
                                "role": "user",
                                "content": f"Validation error: {exc}. Fix and call {tool_name}.",
                            }
                        )
        raise ValueError(f"Anthropic JSON validation failed: {last_err}")


def model_for_role(role: Literal["router", "analyst", "strategy", "research"]) -> str:
    settings = get_settings()
    explicit = {
        "router": settings.esa_model_router,
        "analyst": settings.esa_model_analyst,
        "strategy": settings.esa_model_strategy,
        "research": settings.esa_model_research,
    }[role]
    if explicit:
        return explicit
    if settings.esa_llm_provider == "anthropic":
        return "claude-3-5-haiku-latest" if role == "router" else "claude-3-5-sonnet-latest"
    return "gpt-4o-mini" if role == "router" else "gpt-4o"


def set_test_llm_client(client: LLMClient | None) -> None:
    """Test-only hook to inject FakeLLMClient when ESA_ENV=test."""
    global _test_client_override
    if client is not None and get_settings().esa_env != "test":
        raise RuntimeError("Test LLM override is only allowed when ESA_ENV=test.")
    _test_client_override = client


def get_llm_client() -> LLMClient:
    settings = get_settings()
    if settings.esa_env == "test" and _test_client_override is not None:
        return _test_client_override
    if settings.esa_llm_provider == "anthropic" and settings.esa_llm_api_key:
        base_url = settings.esa_llm_base_url
        if base_url == "https://api.openai.com/v1":
            base_url = "https://api.anthropic.com"
        return AnthropicLLMClient(api_key=settings.esa_llm_api_key, base_url=base_url)
    if settings.esa_llm_provider == "openai_compatible" and settings.esa_llm_api_key:
        return OpenAICompatibleLLMClient(
            api_key=settings.esa_llm_api_key,
            base_url=settings.esa_llm_base_url,
        )
    raise RuntimeError(
        "No real LLM provider configured. Set ESA_LLM_PROVIDER ('anthropic' or "
        "'openai_compatible') and ESA_LLM_API_KEY."
    )
