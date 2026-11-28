"""Conversation and message management."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timeutil import utcnow
from app.models import Conversation, Investigation, Message, User
from app.models.enums import InvestigationStatus
from app.repositories.resources import owned_conversation, paginate
from app.schemas.api import ConversationDetail, ConversationOut, MessageOut

if TYPE_CHECKING:
    from app.container import Container

DEFAULT_TITLE = "New investigation"


def message_out(m: Message) -> MessageOut:
    return MessageOut(
        id=m.id, conversation_id=m.conversation_id, role=m.role, content=m.content,
        investigation_id=m.investigation_id, attachment_ids=[uuid.UUID(a) for a in (m.attachment_ids or [])],
        created_at=m.created_at,
    )


class ConversationService:
    def __init__(self, container: Container) -> None:
        self.c = container

    async def _enrich(self, session: AsyncSession, rows: list[Conversation]) -> list[ConversationOut]:
        if not rows:
            return []
        ids = [r.id for r in rows]
        counts = dict(
            (await session.execute(
                select(Message.conversation_id, func.count()).where(Message.conversation_id.in_(ids))
                .group_by(Message.conversation_id)
            )).all()
        )
        latest = {}
        inv_rows = (await session.execute(
            select(Investigation.conversation_id, Investigation.status, Investigation.created_at)
            .where(Investigation.conversation_id.in_(ids)).order_by(Investigation.created_at)
        )).all()
        for conv_id, status, _ in inv_rows:
            latest[conv_id] = status
        out = []
        for r in rows:
            item = ConversationOut.model_validate(r)
            item.message_count = int(counts.get(r.id, 0))
            status = latest.get(r.id)
            item.last_investigation_status = InvestigationStatus(status) if status else None
            out.append(item)
        return out

    async def create(self, session: AsyncSession, user: User, title: str | None) -> ConversationOut:
        now = utcnow()
        row = Conversation(user_id=user.id, title=(title or DEFAULT_TITLE).strip()[:255] or DEFAULT_TITLE,
                           created_at=now, updated_at=now)
        session.add(row)
        await session.flush()
        return (await self._enrich(session, [row]))[0]

    async def list(self, session: AsyncSession, user: User, limit: int, offset: int
                   ) -> tuple[list[ConversationOut], int]:
        stmt = select(Conversation).where(Conversation.user_id == user.id).order_by(
            Conversation.updated_at.desc(), Conversation.id
        )
        rows, total = await paginate(session, stmt, limit, offset)
        return await self._enrich(session, rows), total

    async def get(self, session: AsyncSession, user: User, conversation_id: uuid.UUID) -> ConversationDetail:
        row = await owned_conversation(session, user.id, conversation_id)
        base = (await self._enrich(session, [row]))[0]
        recent = (await session.scalars(
            select(Message).where(Message.conversation_id == row.id).order_by(Message.created_at.desc()).limit(20)
        )).all()
        return ConversationDetail(**base.model_dump(), recent_messages=[message_out(m) for m in reversed(recent)])

    async def rename(self, session: AsyncSession, user: User, conversation_id: uuid.UUID, title: str
                     ) -> ConversationOut:
        row = await owned_conversation(session, user.id, conversation_id)
        row.title = title.strip()[:255]
        row.updated_at = utcnow()
        await session.flush()
        return (await self._enrich(session, [row]))[0]

    async def delete(self, session: AsyncSession, user: User, conversation_id: uuid.UUID) -> None:
        row = await owned_conversation(session, user.id, conversation_id)
        running = (await session.scalars(
            select(Investigation.id).where(Investigation.conversation_id == row.id,
                                           Investigation.status.in_(["queued", "running"]))
        )).all()
        for inv_id in running:
            self.c.jobs.cancel(str(inv_id))
        await self.c.attachments.delete_for_conversation(session, user.id, row.id)
        await session.delete(row)
        await session.flush()

    async def list_messages(self, session: AsyncSession, user: User, conversation_id: uuid.UUID, limit: int,
                            offset: int) -> tuple[list[MessageOut], int]:
        await owned_conversation(session, user.id, conversation_id)
        stmt = select(Message).where(Message.conversation_id == conversation_id).order_by(
            Message.created_at, Message.id
        )
        rows, total = await paginate(session, stmt, limit, offset)
        return [message_out(m) for m in rows], total
