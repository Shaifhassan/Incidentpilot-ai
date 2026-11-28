"""Cross-encoder reranking (sentence-transformers) with lexical and no-op fallbacks.

Scores are mapped to (0, 1) with a sigmoid over the cross-encoder logit. They are useful for ordering
and thresholding but are NOT calibrated probabilities and are never presented as confidence.
"""

from __future__ import annotations

import logging
import math
import re
import threading
from typing import Protocol

from app.config import Settings

logger = logging.getLogger("incidentpilot.reranker")
_WORD = re.compile(r"[a-z0-9]+(?:[-.][a-z0-9]+)*")
_STOP = {"the", "a", "an", "of", "to", "in", "on", "for", "and", "or", "is", "are", "with", "how", "why", "what"}


class Reranker(Protocol):
    name: str

    def score(self, query: str, texts: list[str]) -> list[float]: ...
    @property
    def loaded(self) -> bool: ...


class CrossEncoderReranker:
    def __init__(self, settings: Settings) -> None:
        self.name = settings.rerank_model
        self._device = settings.embedding_device
        self._cache = settings.hf_home
        self._model = None
        self._lock = threading.Lock()

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def _load(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import CrossEncoder

                    logger.info("loading_rerank_model", extra={"model": self.name})
                    self._model = CrossEncoder(self.name, device=self._device,  # cache: HF_HOME
                                               max_length=512)
        return self._model

    def score(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        import torch

        model = self._load()
        scores = model.predict(
            [(query, t) for t in texts], activation_fn=torch.nn.Identity(), show_progress_bar=False,
            convert_to_numpy=True,
        )
        return [1.0 / (1.0 + math.exp(-float(s))) for s in scores]


class LexicalReranker:
    """Token-overlap reranker used offline/in tests. Deterministic."""

    name = "lexical-overlap"
    loaded = True

    def score(self, query: str, texts: list[str]) -> list[float]:
        q = {t for t in _WORD.findall(query.lower()) if t not in _STOP}
        if not q:
            return [0.0 for _ in texts]
        out = []
        for text in texts:
            words = set(_WORD.findall(text.lower()))
            out.append(len(q & words) / len(q))
        return out


class NoopReranker:
    name = "none"
    loaded = True

    def score(self, query: str, texts: list[str]) -> list[float]:
        n = len(texts)
        return [1.0 - (i / max(n, 1)) * 0.5 for i in range(n)]


def build_reranker(settings: Settings) -> Reranker:
    if settings.rerank_backend == "lexical":
        return LexicalReranker()
    if settings.rerank_backend == "none":
        return NoopReranker()
    return CrossEncoderReranker(settings)
