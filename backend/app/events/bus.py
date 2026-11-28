"""In-process notification bus. Events are always read from PostgreSQL; the bus only wakes streams."""

from __future__ import annotations

import asyncio
from collections import defaultdict


class EventBus:
    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Event]] = defaultdict(set)

    def subscribe(self, investigation_id: str) -> asyncio.Event:
        signal = asyncio.Event()
        self._subscribers[investigation_id].add(signal)
        return signal

    def unsubscribe(self, investigation_id: str, signal: asyncio.Event) -> None:
        subs = self._subscribers.get(investigation_id)
        if subs is not None:
            subs.discard(signal)
            if not subs:
                self._subscribers.pop(investigation_id, None)

    def publish(self, investigation_id: str) -> None:
        for signal in list(self._subscribers.get(investigation_id, ())):
            signal.set()

    def subscriber_count(self, investigation_id: str) -> int:
        return len(self._subscribers.get(investigation_id, ()))
