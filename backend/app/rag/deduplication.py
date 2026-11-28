"""Exact and near-duplicate removal for evidence merged across queries and sources."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Sequence
from typing import TypeVar

T = TypeVar("T")
_WORD = re.compile(r"[a-z0-9]+")


def normalize(text: str) -> str:
    return " ".join(_WORD.findall(text.lower()))


def shingles(text: str, size: int = 5) -> set[str]:
    words = normalize(text).split()
    if len(words) <= size:
        return {" ".join(words)} if words else set()
    return {" ".join(words[i : i + size]) for i in range(len(words) - size + 1)}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def normalize_url(url: str | None) -> str | None:
    if not url:
        return None
    url = url.strip().lower().split("#", 1)[0].rstrip("/")
    for prefix in ("https://", "http://"):
        if url.startswith(prefix):
            url = url[len(prefix):]
    return url.removeprefix("www.")


def deduplicate(
    items: Sequence[T],
    *,
    key: Callable[[T], str | None],
    text: Callable[[T], str],
    threshold: float = 0.85,
) -> tuple[list[T], int]:
    """Keep the first (highest ranked) occurrence. Returns (kept, removed_count).

    1. identical key (chunk id or normalized URL); 2. identical normalized text;
    3. 5-word shingle Jaccard similarity >= threshold.
    """
    kept: list[T] = []
    seen_keys: set[str] = set()
    seen_hashes: set[str] = set()
    kept_shingles: list[set[str]] = []
    removed = 0
    for item in items:
        k = key(item)
        if k and k in seen_keys:
            removed += 1
            continue
        body = text(item)
        digest = hashlib.sha1(normalize(body).encode()).hexdigest()
        if digest in seen_hashes:
            removed += 1
            continue
        sh = shingles(body)
        if any(jaccard(sh, other) >= threshold for other in kept_shingles):
            removed += 1
            continue
        if k:
            seen_keys.add(k)
        seen_hashes.add(digest)
        kept_shingles.append(sh)
        kept.append(item)
    return kept, removed
