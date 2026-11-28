"""Reciprocal Rank Fusion: combine ranked lists without comparing unrelated raw scores."""

from __future__ import annotations

from collections.abc import Hashable, Iterable


def reciprocal_rank_fusion(ranked_lists: Iterable[list[Hashable]], k: int = 60,
                           weights: list[float] | None = None) -> dict[Hashable, float]:
    """score(d) = sum_i w_i / (k + rank_i(d)), ranks starting at 1 (Cormack et al., 2009)."""
    scores: dict[Hashable, float] = {}
    for i, ranked in enumerate(ranked_lists):
        weight = weights[i] if weights else 1.0
        for rank, key in enumerate(ranked, start=1):
            scores[key] = scores.get(key, 0.0) + weight / (k + rank)
    return scores
