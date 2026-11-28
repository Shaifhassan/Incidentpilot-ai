"""FastAPI dependencies for authentication."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_container, get_session
from app.auth.jwt import Identity
from app.core.context import user_id_var
from app.core.errors import AuthenticationError
from app.models import User
from app.repositories.users import UserRepository

bearer_scheme = HTTPBearer(auto_error=False, description="Better Auth JWT (jwt plugin)")


async def get_identity(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> Identity:
    if credentials is None or not credentials.credentials:
        raise AuthenticationError("Missing bearer token")
    container = get_container(request)
    return await container.token_verifier.verify(credentials.credentials)


async def get_current_user(
    identity: Annotated[Identity, Depends(get_identity)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> User:
    user = await UserRepository(session).upsert_from_identity(identity)
    user_id_var.set(str(user.id))
    return user


async def get_current_user_sse(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    access_token: Annotated[
        str | None,
        Query(description="Bearer token for clients (e.g. EventSource) that cannot set headers."),
    ] = None,
) -> User:
    """Auth for long-lived SSE streams. Uses its own short session so no connection is held open."""
    container = get_container(request)
    token = credentials.credentials if credentials else None
    if not token and access_token and container.settings.auth_allow_query_token_for_sse:
        token = access_token
    if not token:
        raise AuthenticationError("Missing bearer token")
    identity = await container.token_verifier.verify(token)
    async with container.db.session() as session:
        user = await UserRepository(session).upsert_from_identity(identity)
    user_id_var.set(str(user.id))
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
