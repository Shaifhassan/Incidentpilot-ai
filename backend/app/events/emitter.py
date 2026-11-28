"""Persisted investigation events with per-investigation monotonic sequence numbers."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections import defaultdict
from typing import Any

from sqlalchemy import func, select

from app.core.redaction import redact_text
from app.database.session import Database
from app.events.bus import EventBus
from app.models import InvestigationEvent

logger = logging.getLogger("incidentpilot.events")

EVENT_TYPES = (
    "investigation.started", "investigation.completed", "investigation.failed", "investigation.cancelled",
    "attachment.processing", "attachment.processed",
    "agent.started", "agent.completed",
    "research.started", "research.query.generated", "research.retry",
    "retrieval.completed", "reranking.completed", "evaluation.completed",
)
TERMINAL_EVENTS = {"investigation.completed", "investigation.failed", "investigation.cancelled"}


def _sanitize(value: Any, depth: int = 0) -> Any:
    if depth > 4:
        return None
    if isinstance(value, str):
        return redact_text(value)[:2000]
    if isinstance(value, dict):
        return {str(k)[:64]: _sanitize(v, depth + 1) for k, v in list(value.items())[:50]}
    if isinstance(value, list | tuple):
        return [_sanitize(v, depth + 1) for v in list(value)[:50]]
    if isinstance(value, int | float | bool) or value is None:
        return value
    return str(value)[:500]


class EventPublisher:
    def __init__(self, db: Database, bus: EventBus) -> None:
        self.db = db
        self.bus = bus
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def emit(self, investigation_id: uuid.UUID, event_type: str, message: str, *, agent: str | None = None,
                   metadata: dict[str, Any] | None = None) -> InvestigationEvent:
        if event_type not in EVENT_TYPES:
            raise ValueError(f"Unknown event type {event_type}")
        key = str(investigation_id)
        async with self._locks[key]:
            async with self.db.session() as session:
                current = await session.scalar(
                    select(func.max(InvestigationEvent.sequence)).where(
                        InvestigationEvent.investigation_id == investigation_id
                    )
                )
                event = InvestigationEvent(
                    investigation_id=investigation_id,
                    sequence=int(current or 0) + 1,
                    agent=agent,
                    event_type=event_type,
                    message=redact_text(message)[:1000],
                    event_metadata=_sanitize(metadata or {}),
                )
                session.add(event)
        if event_type in TERMINAL_EVENTS:
            self._locks.pop(key, None)
        self.bus.publish(key)
        return event

    def bound(self, investigation_id: uuid.UUID):
        async def _emit(event_type: str, message: str, *, agent: str | None = None,
                        metadata: dict[str, Any] | None = None) -> None:
            await self.emit(investigation_id, event_type, message, agent=agent, metadata=metadata)

        return _emit
