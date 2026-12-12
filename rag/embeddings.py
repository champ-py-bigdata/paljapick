"""임베딩. 모든 벡터는 길이 1로 정규화해 돌려준다 (내적 = 코사인 유사도).

- `openai`: `text-embedding-3-small` (1536차원). 운영 기본값.
- `hashing`: 글자 2·3-gram을 해시해 만든 벡터. 외부 호출이 없어 API 키 없는 로컬·CI·평가 기준선에 쓴다.
  의미를 이해하지는 못하고 "비슷한 글자가 많은가"만 본다.

어떤 임베딩을 쓸지는 `RAG_EMBEDDER` 환경 변수로 고른다. 비어 있으면 OpenAI 키가 있을 때 `openai`, 없으면 `hashing`.
"""

from __future__ import annotations

import hashlib
import os
from typing import Protocol

import numpy as np


class Embedder(Protocol):
    name: str
    dim: int

    def embed(self, texts: list[str]) -> np.ndarray:
        """texts 개수 × dim 행렬 (각 행은 길이 1)."""
        ...


def _normalize(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (m / norms).astype(np.float32)


class HashingEmbedder:
    name = "hashing-ngram-512"
    dim = 512

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, text in enumerate(texts):
            s = "".join(text.split())
            for n in (2, 3):
                for j in range(len(s) - n + 1):
                    h = int.from_bytes(
                        hashlib.blake2b(s[j : j + n].encode(), digest_size=4).digest(), "little"
                    )
                    out[i, h % self.dim] += 1.0 if (h >> 31) & 1 else -1.0
        return _normalize(out)


class OpenAIEmbedder:
    dim = 1536
    _BATCH = 96

    def __init__(self, model: str = "text-embedding-3-small"):
        self.model = model
        self.name = f"openai-{model}"

    def embed(self, texts: list[str]) -> np.ndarray:
        from openai import OpenAI

        client = OpenAI(
            api_key=os.getenv("OPENAI_API_KEY"),
            base_url=os.getenv("OPENAI_BASE_URL") or None,
            timeout=30.0,
            max_retries=2,
        )
        rows: list[list[float]] = []
        for i in range(0, len(texts), self._BATCH):
            resp = client.embeddings.create(model=self.model, input=texts[i : i + self._BATCH])
            rows.extend(d.embedding for d in sorted(resp.data, key=lambda d: d.index))
        return _normalize(np.array(rows, dtype=np.float32).reshape(len(texts), -1))


def get_embedder(name: str | None = None) -> Embedder:
    name = name or os.getenv("RAG_EMBEDDER") or ("openai" if os.getenv("OPENAI_API_KEY") else "hashing")
    if name == "openai":
        return OpenAIEmbedder()
    if name == "hashing":
        return HashingEmbedder()
    raise ValueError(f"알 수 없는 임베딩: {name} (openai | hashing)")
