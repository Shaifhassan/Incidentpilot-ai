from __future__ import annotations

from fastapi import APIRouter

from app.auth.dependencies import CurrentUser
from app.schemas.api import UserOut
from app.schemas.common import ERROR_RESPONSES

router = APIRouter(prefix="/auth", tags=["auth"], responses=ERROR_RESPONSES)


@router.get("/me", response_model=UserOut, summary="Current user profile",
            description="The user row is created on the first authenticated request and its profile fields are "
                        "refreshed from the token claims, so no separate sync call is needed.")
async def get_me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
