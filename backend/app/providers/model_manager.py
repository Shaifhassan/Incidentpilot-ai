"""Centralized, LangChain-compatible Model Manager for OpenRouter (BYOK).

Responsibilities:
* resolve the effective model/temperature/max tokens/timeout for each agent (user default + overrides);
* build ``ChatOpenAI`` clients pointed at OpenRouter with the user's own key;
* pick the best structured-output strategy per model from catalog capabilities
  (json_schema -> function_calling -> prompt-and-parse), with a bounded repair retry;
* translate provider failures (auth, credits, rate limits, timeouts) into safe application errors.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Literal, TypeVar

import openai
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from app.agents.llm import StructuredOutputError, parse_into, schema_instructions
from app.config import Settings
from app.core.errors import (
    ProviderAuthError,
    ProviderError,
    ProviderQuotaError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)
from app.models.enums import AGENT_TIERS, AgentName
from app.providers.openrouter import ModelInfo, OpenRouterClient

logger = logging.getLogger("incidentpilot.models")

T = TypeVar("T", bound=BaseModel)
StructuredMethod = Literal["json_schema", "function_calling", "json_mode"] | None


@dataclass(slots=True, frozen=True)
class AgentModelConfig:
    model: str
    temperature: float
    max_output_tokens: int
    timeout_seconds: float
    source: Literal["default", "override"] = "default"


def translate_provider_error(exc: Exception) -> ProviderError:
    if isinstance(exc, ProviderError):
        return exc
    if isinstance(exc, openai.AuthenticationError | openai.PermissionDeniedError):
        return ProviderAuthError("OpenRouter rejected the API key or the request is not permitted")
    if isinstance(exc, openai.RateLimitError):
        return ProviderRateLimitError("OpenRouter rate limit reached; retry later")
    if isinstance(exc, openai.APITimeoutError):
        return ProviderTimeoutError("The model provider timed out")
    if isinstance(exc, openai.APIConnectionError):
        return ProviderError("OpenRouter is unreachable")
    if isinstance(exc, openai.NotFoundError):
        return ProviderError("The selected model is not available on OpenRouter", code="model_unavailable")
    if isinstance(exc, openai.APIStatusError):
        if exc.status_code == 402:
            return ProviderQuotaError("OpenRouter account has insufficient credits")
        if exc.status_code == 400:
            return ProviderError("The model provider rejected the request", code="provider_bad_request")
        return ProviderError(f"The model provider returned HTTP {exc.status_code}")
    return ProviderError("The model provider failed unexpectedly")


def _content_text(message: Any) -> str:
    if message is None:
        return ""
    content = getattr(message, "content", message)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") in ("text", "output_text"):
                parts.append(str(block.get("text", "")))
        return "".join(parts)
    return str(content)


class ModelManager:
    def __init__(self, settings: Settings, client: OpenRouterClient) -> None:
        self.settings = settings
        self.client = client

    # ------------------------------------------------------------------ config
    def resolve(self, agent: AgentName, default_model: str | None, model_config: dict[str, Any] | None
                ) -> AgentModelConfig:
        cfg = model_config or {}
        defaults = cfg.get("defaults") or {}
        override = (cfg.get("agents") or {}).get(agent.value) or {}
        base_model = (default_model or "").strip() or self.settings.effective_default_model
        model = (override.get("model") or "").strip() or base_model
        return AgentModelConfig(
            model=model,
            temperature=float(override.get("temperature", defaults.get("temperature", self.settings.default_temperature))),
            max_output_tokens=int(
                override.get("max_output_tokens", defaults.get("max_output_tokens", self.settings.default_max_output_tokens))
            ),
            timeout_seconds=float(
                override.get("timeout_seconds", defaults.get("timeout_seconds", self.settings.openrouter_timeout_seconds))
            ),
            source="override" if override.get("model") else "default",
        )

    @staticmethod
    def tier(agent: AgentName) -> str:
        return AGENT_TIERS[agent]

    # ------------------------------------------------------------- capability
    async def structured_method(self, model_id: str, api_key: str | None = None) -> StructuredMethod:
        info = await self.client.get_model(model_id, api_key)
        return self.method_for(info)

    @staticmethod
    def method_for(info: ModelInfo | None) -> StructuredMethod:
        if info is None:
            return "json_schema"  # unknown: try, then fall back to prompt-and-parse
        if info.supports_structured_outputs:
            return "json_schema"
        if info.supports_tools:
            return "function_calling"
        if info.supports_response_format:
            return "json_mode"
        return None

    async def check_compatibility(self, model_id: str, api_key: str | None = None) -> tuple[ModelInfo | None, list[str]]:
        """Return (model, warnings). Raises nothing; callers decide whether a missing model is fatal."""
        info = await self.client.get_model(model_id, api_key)
        warnings: list[str] = []
        if info is None:
            return None, ["Model was not found in the OpenRouter catalog"]
        if not info.text_output:
            warnings.append("Model does not produce text output")
        if not (info.supports_structured_outputs or info.supports_tools or info.supports_response_format):
            warnings.append("Model lacks native structured output; prompt-and-parse fallback will be used")
        if info.context_length and info.context_length < 16000:
            warnings.append("Context window below 16k tokens; long attachments may be truncated")
        return info, warnings

    # ----------------------------------------------------------------- models
    def chat_model(self, api_key: str, cfg: AgentModelConfig, *, require_parameters: bool = False) -> BaseChatModel:
        extra_body: dict[str, Any] = {}
        if require_parameters:
            extra_body["provider"] = {"require_parameters": True}
        return ChatOpenAI(
            model=cfg.model,
            api_key=api_key,
            base_url=self.settings.openrouter_base_url,
            temperature=cfg.temperature,
            max_completion_tokens=cfg.max_output_tokens,
            timeout=cfg.timeout_seconds,
            max_retries=self.settings.openrouter_max_retries,
            default_headers=self.client.app_headers(),
            extra_body=extra_body or None,
            use_responses_api=False,
        )

    def for_user(self, api_key: str, default_model: str | None, model_config: dict[str, Any] | None
                 ) -> OpenRouterStructuredLLM:
        return OpenRouterStructuredLLM(self, api_key, default_model, model_config)


class OpenRouterStructuredLLM:
    """StructuredLLM implementation backed by OpenRouter chat models."""

    def __init__(self, manager: ModelManager, api_key: str, default_model: str | None,
                 model_config: dict[str, Any] | None) -> None:
        self._manager = manager
        self._api_key = api_key
        self._default_model = default_model
        self._model_config = model_config or {}

    def config_for(self, agent: AgentName) -> AgentModelConfig:
        return self._manager.resolve(agent, self._default_model, self._model_config)

    async def generate(self, agent: AgentName, system: str, user: str, schema: type[T]) -> T:
        cfg = self.config_for(agent)
        method = await self._manager.structured_method(cfg.model, self._api_key)
        messages: list[BaseMessage] = [SystemMessage(content=system), HumanMessage(content=user)]
        try:
            if method in ("json_schema", "function_calling"):
                try:
                    return await self._native(cfg, method, messages, schema)
                except (StructuredOutputError, openai.BadRequestError, openai.UnprocessableEntityError) as exc:
                    logger.warning("structured_output_fallback", extra={"agent": agent.value, "reason": type(exc).__name__})
            return await self._prompt_and_parse(cfg, messages, schema, json_mode=method == "json_mode")
        except StructuredOutputError as exc:
            raise ProviderError(
                "The model did not return a valid structured response", code="invalid_model_output"
            ) from exc
        except ProviderError:
            raise
        except Exception as exc:  # openai/httpx errors
            raise translate_provider_error(exc) from exc

    async def _native(self, cfg: AgentModelConfig, method: str, messages: list[BaseMessage], schema: type[T]) -> T:
        model = self._manager.chat_model(self._api_key, cfg, require_parameters=True)
        json_schema = schema.model_json_schema()
        json_schema.setdefault("description", schema.__doc__ or schema.__name__)
        runnable = model.with_structured_output(json_schema, method=method, include_raw=True, strict=False)
        out = await runnable.ainvoke(messages)
        parsed = out.get("parsed") if isinstance(out, dict) else out
        if parsed is not None:
            return parse_into(schema, parsed)
        raw_text = _content_text(out.get("raw") if isinstance(out, dict) else None)
        return parse_into(schema, raw_text)

    async def _prompt_and_parse(self, cfg: AgentModelConfig, messages: list[BaseMessage], schema: type[T],
                                *, json_mode: bool) -> T:
        model = self._manager.chat_model(self._api_key, cfg)
        if json_mode:
            model = model.bind(response_format={"type": "json_object"})
        prompt = [*messages, HumanMessage(content=schema_instructions(schema))]
        response = await model.ainvoke(prompt)
        text = _content_text(response)
        try:
            return parse_into(schema, text)
        except StructuredOutputError as first_error:
            repair = [
                *prompt,
                AIMessage(content=text[:4000]),
                HumanMessage(content=f"That response was invalid ({first_error}). Return ONLY the corrected JSON object."),
            ]
            response = await model.ainvoke(repair)
            return parse_into(schema, _content_text(response))
