import hashlib
import math
import re
from typing import Protocol

import httpx

from esa.config import get_settings

TOKEN_RE = re.compile(r"[a-z0-9]+")


class EmbeddingProvider(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class StubEmbeddingProvider:
    """Deterministic unit-normalized feature-hashing embeddings (offline/dev)."""

    def __init__(self, dim: int | None = None) -> None:
        self._dim = dim or get_settings().embedding_dim

    def embed_sync(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self._dim
            tokens = TOKEN_RE.findall(text.lower())
            # Unigrams + bigrams for strong lexical + phrase similarity
            features = tokens + [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
            for feat in features:
                digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
                idx = int.from_bytes(digest[:4], "little") % self._dim
                sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec))
            if norm > 0:
                vec = [v / norm for v in vec]
            out.append(vec)
        return out

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return self.embed_sync(texts)


class OpenAIEmbeddingProvider:
    def __init__(self, api_key: str, model: str) -> None:
        self._api_key = api_key
        self._model = model or "text-embedding-3-small"

    async def embed(self, texts: list[str]) -> list[list[float]]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                "https://api.openai.com/v1/embeddings",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": self._model,
                    "input": texts,
                    "dimensions": get_settings().embedding_dim,
                },
            )
            resp.raise_for_status()
            data = resp.json()["data"]
            return [list(map(float, item["embedding"])) for item in data]


def get_embedding_provider() -> EmbeddingProvider:
    settings = get_settings()
    if (
        settings.esa_llm_provider == "openai"
        and settings.esa_llm_api_key
        and settings.esa_embedding_model
    ):
        return OpenAIEmbeddingProvider(settings.esa_llm_api_key, settings.esa_embedding_model)
    return StubEmbeddingProvider(settings.embedding_dim)
