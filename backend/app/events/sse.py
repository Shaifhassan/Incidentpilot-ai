"""Server-Sent Events streaming with replay (Last-Event-ID / after_sequence) and heartbeats."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator, Callable

from sqlalchemy import select

from app.core.timeutil import utcnow
from app.database.session import Database
from app.events.bus import EventBus
from app.events.emitter import TERMINAL_EVENTS
from app.models import Investigation, InvestigationEvent
from app.models.enums import InvestigationStatus
from app.schemas.investigations import EventOut

TERMINAL_EVENT_GRACE_SECONDS = 5.0


def format_sse(event: EventOut) -> str:
    data = json.dumps(event.model_dump(mode="json"), separators=(",", ":"))
    return f"id: {event.sequence}\nevent: {event.event_type}\ndata: {data}\n\n"


async def stream_events(
    db: Database,
    bus: EventBus,
    investigation_id: uuid.UUID,
    after_sequence: int,
    *,
    heartbeat_seconds: float,
    retry_ms: int,
    is_disconnected: Callable[[], object] | None = None,
) -> AsyncIterator[str]:
    key = str(investigation_id)
    signal = bus.subscribe(key)  # subscribe before replay so no event is missed
    last = after_sequence
    terminal_status_since: float | None = None
    try:
        yield f"retry: {retry_ms}\n\n"
        while True:
            signal.clear()
            async with db.session() as session:
                rows = (
                    await session.scalars(
                        select(InvestigationEvent)
                        .where(InvestigationEvent.investigation_id == investigation_id,
                               InvestigationEvent.sequence > last)
                        .order_by(InvestigationEvent.sequence)
                        .limit(500)
                    )
                ).all()
                status = await session.scalar(select(Investigation.status).where(Investigation.id == investigation_id))
            terminal_sent = False
            for row in rows:
                event = EventOut.from_model(row)
                yield format_sse(event)
                last = row.sequence
                terminal_sent = terminal_sent or row.event_type in TERMINAL_EVENTS
            if terminal_sent:
                return
            if len(rows) == 500:
                continue
            wait_timeout = heartbeat_seconds
            if status is None:
                return
            if InvestigationStatus(status).is_terminal:
                # The status is committed just before the terminal event is emitted; wait briefly for the event so
                # clients always receive it. Close if it never arrives (e.g. crash between the two writes).
                now = time.monotonic()
                terminal_status_since = terminal_status_since or now
                if now - terminal_status_since > TERMINAL_EVENT_GRACE_SECONDS:
                    return
                wait_timeout = 0.25
            if is_disconnected is not None:
                result = is_disconnected()
                if asyncio.iscoroutine(result):
                    result = await result
                if result:
                    return
            try:
                await asyncio.wait_for(signal.wait(), timeout=wait_timeout)
            except TimeoutError:
                if terminal_status_since is None:
                    yield f": heartbeat {utcnow().isoformat()}\n\n"
    finally:
        bus.unsubscribe(key, signal)
