from __future__ import annotations

import uuid

from fastapi import APIRouter, Request, Response, status

from app.api.deps import PaginationDep, SessionDep, get_container
from app.auth.dependencies import CurrentUser
from app.schemas.api import (
    ConversationCreate,
    ConversationDetail,
    ConversationOut,
    ConversationPage,
    ConversationPatch,
    MessageAccepted,
    MessageCreate,
    MessagePage,
)
from app.schemas.common import ERROR_RESPONSES, ErrorResponse

router = APIRouter(prefix="/conversations", tags=["conversations"], responses=ERROR_RESPONSES)


@router.get("", response_model=ConversationPage, summary="List conversations (most recently updated first)")
async def list_conversations(request: Request, user: CurrentUser, session: SessionDep, page: PaginationDep
                             ) -> ConversationPage:
    items, total = await get_container(request).conversations.list(session, user, page.limit, page.offset)
    return ConversationPage(items=items, total=total, limit=page.limit, offset=page.offset)


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED, summary="Create a conversation")
async def create_conversation(request: Request, user: CurrentUser, session: SessionDep,
                              body: ConversationCreate | None = None) -> ConversationOut:
    return await get_container(request).conversations.create(session, user, body.title if body else None)


@router.get("/{conversation_id}", response_model=ConversationDetail, summary="Get a conversation with recent messages")
async def get_conversation(request: Request, conversation_id: uuid.UUID, user: CurrentUser, session: SessionDep
                           ) -> ConversationDetail:
    return await get_container(request).conversations.get(session, user, conversation_id)


@router.patch("/{conversation_id}", response_model=ConversationOut, summary="Rename a conversation")
async def update_conversation(request: Request, conversation_id: uuid.UUID, body: ConversationPatch,
                              user: CurrentUser, session: SessionDep) -> ConversationOut:
    return await get_container(request).conversations.rename(session, user, conversation_id, body.title)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="Delete a conversation, its messages, investigations, events and attachments")
async def delete_conversation(request: Request, conversation_id: uuid.UUID, user: CurrentUser, session: SessionDep
                              ) -> Response:
    await get_container(request).conversations.delete(session, user, conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{conversation_id}/messages", response_model=MessagePage, summary="List messages (oldest first)")
async def list_messages(request: Request, conversation_id: uuid.UUID, user: CurrentUser, session: SessionDep,
                        page: PaginationDep) -> MessagePage:
    items, total = await get_container(request).conversations.list_messages(
        session, user, conversation_id, page.limit, page.offset
    )
    return MessagePage(items=items, total=total, limit=page.limit, offset=page.offset)


@router.post(
    "/{conversation_id}/messages",
    response_model=MessageAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Submit an incident description or follow-up; starts an investigation",
    responses={409: {"model": ErrorResponse, "description": "OpenRouter key not configured"}},
)
async def post_message(request: Request, conversation_id: uuid.UUID, body: MessageCreate, user: CurrentUser,
                       session: SessionDep) -> MessageAccepted:
    return await get_container(request).investigations.submit(session, user, conversation_id, body)
