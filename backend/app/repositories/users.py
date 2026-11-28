from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import Identity
from app.core.timeutil import utcnow
from app.models import User, UserSettings

LOGIN_REFRESH_INTERVAL = timedelta(hours=1)


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: uuid.UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def get_by_external_id(self, external_id: str) -> User | None:
        return await self.session.scalar(select(User).where(User.external_id == external_id))

    async def upsert_from_identity(self, identity: Identity) -> User:
        """Get or create the user for a verified identity and refresh profile fields.

        ``last_login_at`` is refreshed at most once per ``LOGIN_REFRESH_INTERVAL`` so ordinary requests
        stay read-only most of the time.
        """
        user = await self.get_by_external_id(identity.subject)
        if user is None:
            user = User(
                external_id=identity.subject,
                auth_provider=identity.provider,
                email=identity.email,
                display_name=identity.display_name,
                avatar_url=identity.avatar_url,
                last_login_at=utcnow(),
            )
            self.session.add(user)
            try:
                async with self.session.begin_nested():
                    await self.session.flush()
            except IntegrityError:  # concurrent first request for the same user
                user = await self.get_by_external_id(identity.subject)
                assert user is not None
            else:
                self.session.add(UserSettings(user_id=user.id))
                await self.session.flush()
            return user
        changed = False
        for attr in ("email", "display_name", "avatar_url"):
            value = getattr(identity, attr)
            if value and getattr(user, attr) != value:
                setattr(user, attr, value)
                changed = True
        if identity.provider and user.auth_provider != identity.provider:
            user.auth_provider = identity.provider
            changed = True
        now = utcnow()
        if user.last_login_at is None or now - user.last_login_at > LOGIN_REFRESH_INTERVAL:
            user.last_login_at = now
            changed = True
        if changed:
            await self.session.flush()
        return user
