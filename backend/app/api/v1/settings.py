from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.deps import SessionDep, get_container
from app.auth.dependencies import CurrentUser
from app.schemas.api import (
    AgentSettingsIn,
    AgentSettingsOut,
    KeyTestOut,
    ModelCatalogOut,
    OpenRouterKeyIn,
    OpenRouterKeyTestIn,
    SettingsOut,
    SettingsPatch,
    TavilyKeyIn,
    TavilyKeyTestIn,
)
from app.schemas.common import ERROR_RESPONSES

router = APIRouter(tags=["settings"], responses=ERROR_RESPONSES)


@router.get("/settings", response_model=SettingsOut, summary="Get user settings")
async def get_settings(request: Request, user: CurrentUser, session: SessionDep) -> SettingsOut:
    return await get_container(request).settings_service.get(session, user)


@router.patch("/settings", response_model=SettingsOut, summary="Update default model, generation defaults, preferences")
async def update_settings(request: Request, body: SettingsPatch, user: CurrentUser, session: SessionDep
                          ) -> SettingsOut:
    return await get_container(request).settings_service.patch(session, user, body)


@router.put("/settings/openrouter-key", response_model=SettingsOut, summary="Store (encrypted) the user's OpenRouter key",
            description="The key is validated against OpenRouter (unless validate_key=false), encrypted at rest and "
                        "never returned. Only a short hint is exposed.")
async def put_openrouter_key(request: Request, body: OpenRouterKeyIn, user: CurrentUser, session: SessionDep
                             ) -> SettingsOut:
    return await get_container(request).settings_service.put_key(session, user, body.api_key, body.validate_key)


@router.delete("/settings/openrouter-key", response_model=SettingsOut, summary="Remove the stored OpenRouter key")
async def delete_openrouter_key(request: Request, user: CurrentUser, session: SessionDep) -> SettingsOut:
    return await get_container(request).settings_service.delete_key(session, user)


@router.post("/settings/openrouter-key/test", response_model=KeyTestOut, summary="Validate the stored or a supplied key")
async def test_openrouter_key(request: Request, user: CurrentUser, session: SessionDep,
                              body: OpenRouterKeyTestIn | None = None) -> KeyTestOut:
    return await get_container(request).settings_service.test_key(session, user, body.api_key if body else None)


@router.put("/settings/tavily-key", response_model=SettingsOut, summary="Store (encrypted) the user's Tavily key",
            description="Optional. Web research uses only the caller's own key; it is encrypted at rest and never "
                        "returned. Only a short hint is exposed.")
async def put_tavily_key(request: Request, body: TavilyKeyIn, user: CurrentUser, session: SessionDep
                         ) -> SettingsOut:
    return await get_container(request).settings_service.put_tavily_key(session, user, body.api_key, body.validate_key)


@router.delete("/settings/tavily-key", response_model=SettingsOut, summary="Remove the stored Tavily key")
async def delete_tavily_key(request: Request, user: CurrentUser, session: SessionDep) -> SettingsOut:
    return await get_container(request).settings_service.delete_tavily_key(session, user)


@router.post("/settings/tavily-key/test", response_model=KeyTestOut, summary="Validate the stored or a supplied Tavily key")
async def test_tavily_key(request: Request, user: CurrentUser, session: SessionDep,
                          body: TavilyKeyTestIn | None = None) -> KeyTestOut:
    return await get_container(request).settings_service.test_tavily_key(session, user, body.api_key if body else None)


@router.get("/settings/agents", response_model=AgentSettingsOut, summary="Per-agent model configuration")
async def get_agent_settings(request: Request, user: CurrentUser, session: SessionDep) -> AgentSettingsOut:
    return await get_container(request).settings_service.get_agents(session, user)


@router.put("/settings/agents", response_model=AgentSettingsOut, summary="Replace per-agent model overrides",
            description="Agents omitted from the payload inherit the default model.")
async def put_agent_settings(request: Request, body: AgentSettingsIn, user: CurrentUser, session: SessionDep
                             ) -> AgentSettingsOut:
    return await get_container(request).settings_service.put_agents(session, user, body)


@router.get("/models", response_model=ModelCatalogOut, tags=["models"], summary="OpenRouter model catalog",
            description="Retrieved dynamically from OpenRouter and cached in-process.")
async def list_models(
    request: Request,
    user: CurrentUser,
    session: SessionDep,
    q: Annotated[str | None, Query(max_length=100, description="Filter by id/name substring")] = None,
    structured_output: Annotated[bool, Query(description="Only models with structured outputs or tools")] = False,
    free: Annotated[bool, Query(description="Only free models")] = False,
    refresh: Annotated[bool, Query(description="Bypass the catalog cache")] = False,
) -> ModelCatalogOut:
    return await get_container(request).settings_service.catalog(session, user, q, structured_output, free, refresh)
