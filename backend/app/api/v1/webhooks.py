from __future__ import annotations

import uuid

from fastapi import APIRouter, Request, Response, status

from app.api.deps import PaginationDep, SessionDep, get_container
from app.auth.dependencies import CurrentUser
from app.schemas.api import (
    WebhookCreate,
    WebhookDeliveryPage,
    WebhookOut,
    WebhookPage,
    WebhookPatch,
    WebhookSendOut,
)
from app.schemas.common import ERROR_RESPONSES, ErrorResponse

router = APIRouter(tags=["webhooks"], responses=ERROR_RESPONSES)


@router.get("/webhooks", response_model=WebhookPage, summary="List webhook destinations")
async def list_webhooks(request: Request, user: CurrentUser, session: SessionDep, page: PaginationDep) -> WebhookPage:
    items, total = await get_container(request).webhooks.list(session, user, page.limit, page.offset)
    return WebhookPage(items=items, total=total, limit=page.limit, offset=page.offset)


@router.post("/webhooks", response_model=WebhookOut, status_code=status.HTTP_201_CREATED,
             summary="Create a webhook destination (SSRF-validated)")
async def create_webhook(request: Request, body: WebhookCreate, user: CurrentUser, session: SessionDep) -> WebhookOut:
    return await get_container(request).webhooks.create(session, user, body)


@router.patch("/webhooks/{webhook_id}", response_model=WebhookOut,
              summary="Update name/url/secret or enable/disable a webhook")
async def update_webhook(request: Request, webhook_id: uuid.UUID, body: WebhookPatch, user: CurrentUser,
                         session: SessionDep) -> WebhookOut:
    return await get_container(request).webhooks.patch(session, user, webhook_id, body)


@router.delete("/webhooks/{webhook_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a webhook")
async def delete_webhook(request: Request, webhook_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> Response:
    await get_container(request).webhooks.delete(session, user, webhook_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/webhooks/{webhook_id}/test", response_model=WebhookSendOut, summary="Send a test event")
async def test_webhook(request: Request, webhook_id: uuid.UUID, user: CurrentUser, session: SessionDep
                       ) -> WebhookSendOut:
    return await get_container(request).webhooks.test(session, user, webhook_id)


@router.get("/webhooks/{webhook_id}/deliveries", response_model=WebhookDeliveryPage, summary="Delivery history")
async def list_webhook_deliveries(request: Request, webhook_id: uuid.UUID, user: CurrentUser, session: SessionDep,
                                  page: PaginationDep) -> WebhookDeliveryPage:
    items, total = await get_container(request).webhooks.deliveries(session, user, webhook_id, page.limit, page.offset)
    return WebhookDeliveryPage(items=items, total=total, limit=page.limit, offset=page.offset)


@router.post("/investigations/{investigation_id}/webhooks/{webhook_id}/send", response_model=WebhookSendOut,
             summary="Send an approved investigation report to a webhook (explicit user action)",
             responses={409: {"model": ErrorResponse, "description": "Report not ready or webhook disabled"}})
async def send_investigation_webhook(request: Request, investigation_id: uuid.UUID, webhook_id: uuid.UUID,
                                     user: CurrentUser, session: SessionDep) -> WebhookSendOut:
    return await get_container(request).webhooks.send_report(session, user, investigation_id, webhook_id)
