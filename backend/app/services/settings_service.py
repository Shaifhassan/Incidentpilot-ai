"""User settings, BYOK OpenRouter key management, per-agent model configuration and model catalog."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import SecretDecryptionError, key_hint
from app.core.errors import AppError, ConflictError, ProviderError, ValidationFailedError
from app.core.timeutil import utcnow
from app.models import User, UserSettings
from app.models.enums import AGENT_TIERS, AgentName
from app.providers.openrouter import ModelInfo
from app.repositories.resources import user_settings
from app.schemas.api import (
    AgentModelOverride,
    AgentSettingOut,
    AgentSettingsIn,
    AgentSettingsOut,
    KeyTestOut,
    ModelCatalogOut,
    ModelOut,
    OpenRouterKeyStatus,
    SettingsOut,
    SettingsPatch,
    TavilyKeyStatus,
)

if TYPE_CHECKING:
    from app.container import Container


def model_out(m: ModelInfo) -> ModelOut:
    return ModelOut(
        id=m.id, name=m.name, description=(m.description or None) and m.description[:500],
        context_length=m.context_length, max_completion_tokens=m.max_completion_tokens,
        prompt_price_per_token=m.prompt_price_per_token, completion_price_per_token=m.completion_price_per_token,
        supports_tools=m.supports_tools, supports_structured_outputs=m.supports_structured_outputs,
        supports_response_format=m.supports_response_format, input_modalities=m.input_modalities,
        output_modalities=m.output_modalities, is_free=m.is_free,
    )


class SettingsService:
    def __init__(self, container: Container) -> None:
        self.c = container
        self.settings = container.settings

    # ------------------------------------------------------------------ helpers
    def decrypt_key(self, row: UserSettings) -> str | None:
        if not row.encrypted_openrouter_key:
            return None
        try:
            return self.c.secret_box.decrypt(row.encrypted_openrouter_key)
        except SecretDecryptionError:
            return None

    def decrypt_tavily_key(self, row: UserSettings) -> str | None:
        if not row.encrypted_tavily_key:
            return None
        try:
            return self.c.secret_box.decrypt(row.encrypted_tavily_key)
        except SecretDecryptionError:
            return None

    def _out(self, row: UserSettings) -> SettingsOut:
        cfg = row.model_config_data or {}
        defaults = cfg.get("defaults") or {}
        return SettingsOut(
            default_model=row.default_model or self.settings.effective_default_model,
            default_model_is_user_set=bool(row.default_model),
            temperature=float(defaults.get("temperature", self.settings.default_temperature)),
            max_output_tokens=int(defaults.get("max_output_tokens", self.settings.default_max_output_tokens)),
            timeout_seconds=float(defaults.get("timeout_seconds", self.settings.openrouter_timeout_seconds)),
            preferences=row.preferences or {},
            openrouter_key=OpenRouterKeyStatus(
                # "configured" means usable: a stored key that can't be decrypted (e.g. the encryption key
                # changed) must prompt the user to re-enter it instead of failing later in an investigation.
                configured=self.decrypt_key(row) is not None,
                hint=row.openrouter_key_hint if row.encrypted_openrouter_key else None,
                validated_at=row.openrouter_key_validated_at,
            ),
            tavily_key=TavilyKeyStatus(
                configured=self.decrypt_tavily_key(row) is not None,
                hint=row.tavily_key_hint if row.encrypted_tavily_key else None,
                validated_at=row.tavily_key_validated_at,
            ),
            updated_at=row.updated_at,
        )

    # ------------------------------------------------------------------ settings
    async def get(self, session: AsyncSession, user: User) -> SettingsOut:
        return self._out(await user_settings(session, user.id))

    async def patch(self, session: AsyncSession, user: User, body: SettingsPatch) -> SettingsOut:
        row = await user_settings(session, user.id)
        data = body.model_dump(exclude_unset=True)
        if "default_model" in data:
            model_id = (data["default_model"] or "").strip()
            if model_id:
                await self._require_model(model_id, self.decrypt_key(row))
            row.default_model = model_id or None
        cfg: dict[str, Any] = dict(row.model_config_data or {})
        defaults = dict(cfg.get("defaults") or {})
        for key in ("temperature", "max_output_tokens", "timeout_seconds"):
            if key in data:
                if data[key] is None:
                    defaults.pop(key, None)
                else:
                    defaults[key] = data[key]
        cfg["defaults"] = defaults
        row.model_config_data = cfg
        if "preferences" in data and data["preferences"] is not None:
            if len(str(data["preferences"])) > 10_000:
                raise ValidationFailedError("Preferences payload is too large")
            row.preferences = data["preferences"]
        row.updated_at = utcnow()
        await session.flush()
        return self._out(row)

    async def _require_model(self, model_id: str, api_key: str | None) -> list[str]:
        info, warnings = await self.c.model_manager.check_compatibility(model_id, api_key)
        if info is None:
            if self.c.openrouter.catalog_cached_at is None:
                # Catalog unreachable: accept and warn rather than block configuration.
                return ["OpenRouter catalog unavailable; model id not verified"]
            raise ValidationFailedError(f"Model '{model_id}' is not available on OpenRouter", code="model_not_found")
        if not info.text_output:
            raise ValidationFailedError(f"Model '{model_id}' does not produce text", code="model_incompatible")
        return warnings

    # ---------------------------------------------------------------- BYOK key
    async def put_key(self, session: AsyncSession, user: User, api_key: str, validate: bool) -> SettingsOut:
        api_key = api_key.strip()
        row = await user_settings(session, user.id)
        validated_at = None
        if validate:
            info = await self.c.openrouter.validate_key(api_key)
            if not info.valid:
                raise AppError("OpenRouter rejected this API key", code="invalid_openrouter_key", status_code=400)
            validated_at = utcnow()
        row.encrypted_openrouter_key = self.c.secret_box.encrypt(api_key)
        row.openrouter_key_hint = key_hint(api_key)
        row.openrouter_key_validated_at = validated_at
        row.updated_at = utcnow()
        await session.flush()
        return self._out(row)

    async def delete_key(self, session: AsyncSession, user: User) -> SettingsOut:
        row = await user_settings(session, user.id)
        row.encrypted_openrouter_key = None
        row.openrouter_key_hint = None
        row.openrouter_key_validated_at = None
        row.updated_at = utcnow()
        await session.flush()
        return self._out(row)

    async def test_key(self, session: AsyncSession, user: User, api_key: str | None) -> KeyTestOut:
        row = await user_settings(session, user.id)
        key = api_key.strip() if api_key else self.decrypt_key(row)
        if not key:
            raise ConflictError("No OpenRouter API key is configured", code="openrouter_key_missing")
        try:
            info = await self.c.openrouter.validate_key(key)
        except ProviderError as exc:
            return KeyTestOut(valid=False, message=exc.message)
        if info.valid and api_key is None:
            row.openrouter_key_validated_at = utcnow()
            await session.flush()
        return KeyTestOut(
            valid=info.valid, label=info.label, limit=info.limit, usage=info.usage,
            limit_remaining=info.limit_remaining, is_free_tier=info.is_free_tier,
            message="Key is valid" if info.valid else "OpenRouter rejected this API key",
        )

    # -------------------------------------------------------------- BYOK Tavily
    async def put_tavily_key(self, session: AsyncSession, user: User, api_key: str, validate: bool) -> SettingsOut:
        api_key = api_key.strip()
        row = await user_settings(session, user.id)
        validated_at = None
        if validate:
            if not await self._tavily_valid(api_key):
                raise AppError("Tavily rejected this API key", code="invalid_tavily_key", status_code=400)
            validated_at = utcnow()
        row.encrypted_tavily_key = self.c.secret_box.encrypt(api_key)
        row.tavily_key_hint = key_hint(api_key)
        row.tavily_key_validated_at = validated_at
        row.updated_at = utcnow()
        await session.flush()
        return self._out(row)

    async def delete_tavily_key(self, session: AsyncSession, user: User) -> SettingsOut:
        row = await user_settings(session, user.id)
        row.encrypted_tavily_key = None
        row.tavily_key_hint = None
        row.tavily_key_validated_at = None
        row.updated_at = utcnow()
        await session.flush()
        return self._out(row)

    async def test_tavily_key(self, session: AsyncSession, user: User, api_key: str | None) -> KeyTestOut:
        row = await user_settings(session, user.id)
        key = api_key.strip() if api_key else self.decrypt_tavily_key(row)
        if not key:
            raise ConflictError("No Tavily API key is configured", code="tavily_key_missing")
        try:
            valid = await self._tavily_valid(key)
        except ProviderError as exc:
            return KeyTestOut(valid=False, message=exc.message)
        if valid and api_key is None:
            row.tavily_key_validated_at = utcnow()
            await session.flush()
        return KeyTestOut(valid=valid, message="Key is valid" if valid else "Tavily rejected this API key")

    async def _tavily_valid(self, api_key: str) -> bool:
        client = self.c.tavily_for(api_key)
        if client is None:
            raise ProviderError("Web research is disabled on this server", code="web_research_unavailable")
        return await client.validate()

    # ----------------------------------------------------------- agent models
    def _agents_out(self, row: UserSettings, warnings: dict[str, list[str]] | None = None) -> AgentSettingsOut:
        cfg = row.model_config_data or {}
        overrides = cfg.get("agents") or {}
        default_model = row.default_model or self.settings.effective_default_model
        items = []
        for agent in AgentName:
            resolved = self.c.model_manager.resolve(agent, row.default_model, cfg)
            tier = AGENT_TIERS[agent]
            items.append(
                AgentSettingOut(
                    agent=agent,
                    recommended_tier=tier,  # type: ignore[arg-type]
                    recommended_model=self.settings.recommended_light_model if tier == "light"
                    else self.settings.recommended_strong_model,
                    override=AgentModelOverride(**(overrides.get(agent.value) or {})),
                    effective_model=resolved.model,
                    effective_temperature=resolved.temperature,
                    effective_max_output_tokens=resolved.max_output_tokens,
                    effective_timeout_seconds=resolved.timeout_seconds,
                    inherits_default=resolved.source == "default",
                )
            )
        return AgentSettingsOut(default_model=default_model, agents=items, warnings=warnings or {})

    async def get_agents(self, session: AsyncSession, user: User) -> AgentSettingsOut:
        return self._agents_out(await user_settings(session, user.id))

    async def put_agents(self, session: AsyncSession, user: User, body: AgentSettingsIn) -> AgentSettingsOut:
        row = await user_settings(session, user.id)
        api_key = self.decrypt_key(row)
        warnings: dict[str, list[str]] = {}
        agents_cfg: dict[str, Any] = {}
        for agent, override in body.agents.items():
            data = override.model_dump(exclude_none=True)
            if data.get("model"):
                data["model"] = data["model"].strip()
                if body.validate_models:
                    w = await self._require_model(data["model"], api_key)
                    if w:
                        warnings[agent.value] = w
            if data:
                agents_cfg[agent.value] = data
        cfg = dict(row.model_config_data or {})
        cfg["agents"] = agents_cfg  # PUT replaces all overrides
        row.model_config_data = cfg
        row.updated_at = utcnow()
        await session.flush()
        return self._agents_out(row, warnings)

    # ------------------------------------------------------------------ catalog
    async def catalog(self, session: AsyncSession, user: User, q: str | None, structured_only: bool,
                      free_only: bool, refresh: bool) -> ModelCatalogOut:
        row = await user_settings(session, user.id)
        models = await self.c.openrouter.list_models(self.decrypt_key(row), force=refresh)
        items = []
        needle = (q or "").lower().strip()
        for m in models:
            if needle and needle not in m.id.lower() and needle not in m.name.lower():
                continue
            if structured_only and not (m.supports_structured_outputs or m.supports_tools):
                continue
            if free_only and not m.is_free:
                continue
            if not m.text_output:
                continue
            items.append(model_out(m))
        return ModelCatalogOut(
            items=items, total=len(items),
            recommended={"default": self.settings.effective_default_model,
                         "light": self.settings.recommended_light_model,
                         "strong": self.settings.recommended_strong_model},
        )
