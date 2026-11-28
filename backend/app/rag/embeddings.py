"""Local embedding models (Sentence Transformers) with a deterministic offline fallback for tests."""

from __future__ import annotations

import hashlib
import logging
import math
import re
import threading
from typing import Protocol

from app.config import Settings

logger = logging.getLogger("incidentpilot.embeddings")

_TOKEN = re.compile(r"[A-Za-z0-9_]+(?:[-.][A-Za-z0-9_]+)*")

BGE_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


class Embedder(Protocol):
    name: str

    @property
    def dimension(self) -> int: ...
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...
    def embed_queries(self, texts: list[str]) -> list[list[float]]: ...
    def tokenize(self, text: str) -> list[int] | list[str]: ...
    @property
    def loaded(self) -> bool: ...


class SentenceTransformerEmbedder:
    """Wraps ``sentence_transformers.SentenceTransformer``; loads lazily on first use (thread-safe)."""

    def __init__(self, settings: Settings) -> None:
        self.name = settings.embedding_model
        self._device = settings.embedding_device
        self._batch_size = settings.embedding_batch_size
        self._cache = settings.hf_home
        self._model = None
        self._lock = threading.Lock()
        self._query_prefix = BGE_QUERY_INSTRUCTION if "bge" in self.name.lower() else ""

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def _load(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer

                    logger.info("loading_embedding_model", extra={"model": self.name})
                    self._model = SentenceTransformer(self.name, device=self._device)  # cache: HF_HOME
        return self._model

    @property
    def dimension(self) -> int:
        model = self._load()
        getter = getattr(model, "get_embedding_dimension", None) or model.get_sentence_embedding_dimension
        return int(getter())

    def _encode(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = self._load().encode(
            texts, batch_size=self._batch_size, normalize_embeddings=True, convert_to_numpy=True,
            show_progress_bar=False,
        )
        return [v.astype("float32").tolist() for v in vectors]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._encode(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._encode([self._query_prefix + text])[0]

    def embed_queries(self, texts: list[str]) -> list[list[float]]:
        return self._encode([self._query_prefix + t for t in texts])

    def tokenize(self, text: str) -> list[int]:
        tokenizer = self._load().tokenizer
        return tokenizer.encode(text, add_special_tokens=False)


class HashingEmbedder:
    """Deterministic feature-hashing embedder. TEST/OFFLINE ONLY - not semantically meaningful."""

    def __init__(self, dimension: int = 384) -> None:
        self.name = f"hashing-{dimension}"
        self._dim = dimension

    @property
    def loaded(self) -> bool:
        return True

    @property
    def dimension(self) -> int:
        return self._dim

    def tokenize(self, text: str) -> list[str]:
        return [t.lower() for t in _TOKEN.findall(text)]

    def _vector(self, text: str) -> list[float]:
        vec = [0.0] * self._dim
        tokens = self.tokenize(text)
        features = tokens + [f"{a} {b}" for a, b in zip(tokens, tokens[1:], strict=False)]
        for feature in features:
            digest = hashlib.md5(feature.encode()).digest()
            idx = int.from_bytes(digest[:4], "little") % self._dim
            sign = 1.0 if digest[4] & 1 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)

    def embed_queries(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]


def build_embedder(settings: Settings) -> Embedder:
    if settings.embedding_backend == "hash":
        return HashingEmbedder()
    return SentenceTransformerEmbedder(settings)
