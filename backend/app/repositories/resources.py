"""Ownership-scoped data access. Every lookup filters by the caller's user id; resources owned by
someone else are reported as *not found* so their existence is not disclosed."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError, PermissionDeniedError
from app.models import (
    Attachment,
    Conversation,
    Investigation,
    KnowledgeDocument,
    UserSettings,
    WebhookConfig,
)
from app.models.enums import DocumentScope


async def paginate(session: AsyncSession, stmt: Select[Any], limit: int, offset: int) -> tuple[list[Any], int]:
    total = await session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = (await session.scalars(stmt.limit(limit).offset(offset))).all()
    return list(rows), int(total or 0)


async def owned_conversation(session: AsyncSession, user_id: uuid.UUID, conversation_id: uuid.UUID) -> Conversation:
    row = await session.scalar(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user_id)
    )
    if row is None:
        raise NotFoundError("Conversation not found")
    return row


async def owned_investigation(session: AsyncSession, user_id: uuid.UUID, investigation_id: uuid.UUID
                              ) -> Investigation:
    row = await session.scalar(
        select(Investigation).where(Investigation.id == investigation_id, Investigation.user_id == user_id)
    )
    if row is None:
        raise NotFoundError("Investigation not found")
    return row


async def owned_attachment(session: AsyncSession, user_id: uuid.UUID, attachment_id: uuid.UUID) -> Attachment:
    row = await session.scalar(
        select(Attachment).where(Attachment.id == attachment_id, Attachment.user_id == user_id)
    )
    if row is None:
        raise NotFoundError("Attachment not found")
    return row


async def accessible_document(session: AsyncSession, user_id: uuid.UUID, document_id: uuid.UUID
                              ) -> KnowledgeDocument:
    row = await session.scalar(
        select(KnowledgeDocument).where(
            KnowledgeDocument.id == document_id,
            or_(KnowledgeDocument.scope == DocumentScope.system.value, KnowledgeDocument.owner_id == user_id),
        )
    )
    if row is None:
        raise NotFoundError("Document not found")
    return row


async def owned_document(session: AsyncSession, user_id: uuid.UUID, document_id: uuid.UUID) -> KnowledgeDocument:
    row = await accessible_document(session, user_id, document_id)
    if row.scope == DocumentScope.system.value or row.owner_id != user_id:
        raise PermissionDeniedError("System knowledge-base documents are read-only", code="read_only_document")
    return row


async def owned_webhook(session: AsyncSession, user_id: uuid.UUID, webhook_id: uuid.UUID) -> WebhookConfig:
    row = await session.scalar(
        select(WebhookConfig).where(WebhookConfig.id == webhook_id, WebhookConfig.user_id == user_id)
    )
    if row is None:
        raise NotFoundError("Webhook not found")
    return row


async def user_settings(session: AsyncSession, user_id: uuid.UUID) -> UserSettings:
    row = await session.get(UserSettings, user_id)
    if row is None:
        row = UserSettings(user_id=user_id, model_config_data={}, preferences={})
        session.add(row)
        await session.flush()
    return row
