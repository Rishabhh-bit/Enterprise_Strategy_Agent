from __future__ import annotations

import hashlib
import math
import re

TOKEN_RE = re.compile(r"[a-z0-9]+")


class FakeEmbeddingProvider:
    """Deterministic unit-normalized feature-hashing embeddings (tests only)."""

    model_name = "fake-hash-1024"

    def __init__(self, dim: int = 1024) -> None:
        self._dim = dim

    def embed_sync(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self._dim
            tokens = TOKEN_RE.findall(text.lower())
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
