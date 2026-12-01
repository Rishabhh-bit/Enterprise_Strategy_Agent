from __future__ import annotations

import math
from typing import Protocol

import httpx

from esa.config import get_settings


class EmbeddingProvider(Protocol):
    model_name: str

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


_test_embedder_override: EmbeddingProvider | None = None


def _fit_and_normalize(vec: list[float], target_dim: int) -> list[float]:
    if len(vec) < target_dim:
        vec = vec + [0.0] * (target_dim - len(vec))
    elif len(vec) > target_dim:
        vec = vec[:target_dim]
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


class OpenAICompatibleEmbeddingProvider:
    """Real embedding provider supporting OpenAI, Ollama (/v1/embeddings), and compatible APIs."""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        dim: int | None = None,
    ) -> None:
        self._api_key = api_key
        self.model_name = model or "text-embedding-3-small"
        self._base_url = base_url.rstrip("/")
        self._dim = dim or get_settings().embedding_dim

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        headers: dict[str, str] = {}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                f"{self._base_url}/embeddings",
                headers=headers,
                json={"model": self.model_name, "input": texts},
            )
            resp.raise_for_status()
            data = resp.json()["data"]
            return [
                _fit_and_normalize(list(map(float, item["embedding"])), self._dim) for item in data
            ]


def set_test_embedding_provider(provider: EmbeddingProvider | None) -> None:
    """Test-only hook to inject FakeEmbeddingProvider when ESA_ENV=test."""
    global _test_embedder_override
    if provider is not None and get_settings().esa_env != "test":
        raise RuntimeError("Test embedding override is only allowed when ESA_ENV=test.")
    _test_embedder_override = provider


def get_embedding_provider() -> EmbeddingProvider:
    settings = get_settings()
    if settings.esa_env == "test" and _test_embedder_override is not None:
        return _test_embedder_override
    if settings.esa_embedding_model and (
        settings.esa_llm_api_key or "localhost" in settings.esa_llm_base_url
    ):
        return OpenAICompatibleEmbeddingProvider(
            api_key=settings.esa_llm_api_key or "ollama",
            model=settings.esa_embedding_model,
            base_url=settings.esa_llm_base_url,
            dim=settings.embedding_dim,
        )
    raise RuntimeError(
        "No real embedding provider configured. Set ESA_EMBEDDING_MODEL and ESA_LLM_API_KEY."
    )
