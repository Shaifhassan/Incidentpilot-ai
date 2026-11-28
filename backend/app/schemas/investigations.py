"""Investigation event schema (shared by SSE and event-history)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models import InvestigationEvent
from app.schemas.common import Page

EventType = Literal[
    "investigation.started", "investigation.completed", "investigation.failed", "investigation.cancelled",
    "attachment.processing", "attachment.processed",
    "agent.started", "agent.completed",
    "research.started", "research.query.generated", "research.retry",
    "retrieval.completed", "reranking.completed", "evaluation.completed",
]


class EventOut(BaseModel):
    id: uuid.UUID = Field(description="Persisted event id")
    investigation_id: uuid.UUID
    sequence: int = Field(description="Monotonic per investigation; also the SSE `id:` field")
    event_type: EventType
    timestamp: datetime
    agent: str | None = None
    message: str = Field(description="Public progress message")
    metadata: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_model(cls, row: InvestigationEvent) -> EventOut:
        return cls(
            id=row.id,
            investigation_id=row.investigation_id,
            sequence=row.sequence,
            event_type=row.event_type,  # type: ignore[arg-type]
            timestamp=row.created_at,
            agent=row.agent,
            message=row.message,
            metadata=row.event_metadata or {},
        )


class EventPage(Page[EventOut]):
    pass
