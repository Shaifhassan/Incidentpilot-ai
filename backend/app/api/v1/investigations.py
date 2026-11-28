from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse

from app.api.deps import PaginationDep, SessionDep, get_container
from app.auth.dependencies import CurrentUser, get_current_user_sse
from app.events.sse import stream_events
from app.models import User
from app.models.enums import InvestigationStatus
from app.repositories.resources import owned_investigation
from app.schemas.api import CancelOut, InvestigationOut, InvestigationPage
from app.schemas.common import ERROR_RESPONSES, ErrorResponse
from app.schemas.investigations import EventPage
from app.schemas.report import IncidentReport

router = APIRouter(prefix="/investigations", tags=["investigations"], responses=ERROR_RESPONSES)


@router.get("", response_model=InvestigationPage, summary="List investigations")
async def list_investigations(
    request: Request, user: CurrentUser, session: SessionDep, page: PaginationDep,
    conversation_id: uuid.UUID | None = None, status: InvestigationStatus | None = None,
) -> InvestigationPage:
    items, total = await get_container(request).investigations.list(
        session, user, conversation_id, status, page.limit, page.offset
    )
    return InvestigationPage(items=items, total=total, limit=page.limit, offset=page.offset)


@router.get("/{investigation_id}", response_model=InvestigationOut, summary="Investigation status and metadata")
async def get_investigation(request: Request, investigation_id: uuid.UUID, user: CurrentUser, session: SessionDep
                            ) -> InvestigationOut:
    return await get_container(request).investigations.get(session, user, investigation_id)


@router.get("/{investigation_id}/result", response_model=IncidentReport, summary="Structured incident report",
            responses={409: {"model": ErrorResponse, "description": "Investigation not completed yet"}})
async def get_investigation_result(request: Request, investigation_id: uuid.UUID, user: CurrentUser,
                                   session: SessionDep) -> IncidentReport:
    return await get_container(request).investigations.result(session, user, investigation_id)


@router.get(
    "/{investigation_id}/events",
    summary="Server-Sent Events stream of public progress (with replay)",
    description=(
        "`text/event-stream`. Each frame has `id:` (sequence), `event:` (event type) and `data:` (EventOut JSON). "
        "Reconnect with the `Last-Event-ID` header or `after_sequence` to replay missed events. Heartbeat comments "
        "are sent every SSE_HEARTBEAT_SECONDS. The stream closes after a terminal event. Authenticate with the "
        "Authorization header or, for EventSource, the `access_token` query parameter."
    ),
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "SSE stream"}},
)
async def stream_investigation_events(
    request: Request,
    investigation_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user_sse)],
    after_sequence: Annotated[int | None, Query(ge=0)] = None,
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
) -> StreamingResponse:
    c = get_container(request)
    async with c.db.session() as session:
        await owned_investigation(session, user.id, investigation_id)
    after = after_sequence
    if after is None and last_event_id and last_event_id.isdigit():
        after = int(last_event_id)
    generator = stream_events(
        c.db, c.bus, investigation_id, after or 0, heartbeat_seconds=c.settings.sse_heartbeat_seconds,
        retry_ms=c.settings.sse_retry_ms, is_disconnected=request.is_disconnected,
    )
    return StreamingResponse(
        generator, media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


@router.get("/{investigation_id}/event-history", response_model=EventPage, summary="Persisted events as JSON")
async def get_event_history(
    request: Request, investigation_id: uuid.UUID, user: CurrentUser, session: SessionDep,
    after_sequence: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> EventPage:
    items, total = await get_container(request).investigations.events(
        session, user, investigation_id, after_sequence, limit, offset
    )
    return EventPage(items=items, total=total, limit=limit, offset=offset)


@router.post("/{investigation_id}/cancel", response_model=CancelOut, summary="Cooperatively cancel an investigation",
             responses={409: {"model": ErrorResponse, "description": "Already finished"}})
async def cancel_investigation(request: Request, investigation_id: uuid.UUID, user: CurrentUser,
                               session: SessionDep) -> CancelOut:
    status = await get_container(request).investigations.cancel(session, user, investigation_id)
    message = "Investigation cancelled" if status == InvestigationStatus.cancelled else "Cancellation requested"
    return CancelOut(investigation_id=investigation_id, status=status, message=message)
