"""Request/response schemas for the REST API (stable contract for the TypeScript frontend)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import AnyHttpUrl, BaseModel, Field, field_validator

from app.models.enums import (
    AgentName,
    AttachmentStatus,
    DeliveryStatus,
    DocumentScope,
    IndexingStatus,
    InvestigationStatus,
    MessageRole,
    Severity,
)
from app.schemas.common import ApiModel, Page

# ----------------------------------------------------------------------------- info/health


class HealthOut(BaseModel):
    status: Literal["ok"] = "ok"
    version: str


class ReadinessCheck(BaseModel):
    name: str
    ok: bool
    detail: str | None = None


class ReadyOut(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: list[ReadinessCheck]


class InfoOut(BaseModel):
    name: str
    version: str
    environment: str
    api_prefix: str = "/api/v1"
    auth_provider: str = "better-auth"
    agents: list[AgentName]
    embedding_model: str
    rerank_model: str
    web_research_available: bool
    max_upload_size_mb: int
    allowed_attachment_extensions: list[str]
    max_research_retries: int
    default_model: str
    models_loaded: dict[str, bool]


# ------------------------------------------------------------------------------------ auth


class UserOut(ApiModel):
    id: uuid.UUID
    external_id: str
    auth_provider: str | None
    email: str | None
    display_name: str | None
    avatar_url: str | None
    created_at: datetime
    last_login_at: datetime | None


# -------------------------------------------------------------------------------- settings


class OpenRouterKeyStatus(BaseModel):
    configured: bool
    hint: str | None = Field(default=None, description="Last characters of the key, e.g. '…a1b2'")
    validated_at: datetime | None = None


class TavilyKeyStatus(BaseModel):
    configured: bool
    hint: str | None = Field(default=None, description="Last characters of the key, e.g. '…a1b2'")
    validated_at: datetime | None = None


class SettingsOut(BaseModel):
    default_model: str = Field(description="Effective default model used by all agents without overrides")
    default_model_is_user_set: bool
    temperature: float
    max_output_tokens: int
    timeout_seconds: float
    preferences: dict[str, Any]
    openrouter_key: OpenRouterKeyStatus
    tavily_key: TavilyKeyStatus = Field(
        default_factory=lambda: TavilyKeyStatus(configured=False),
        description="Optional user-supplied Tavily key; web research is skipped without it")
    updated_at: datetime | None = None


class SettingsPatch(BaseModel):
    default_model: str | None = Field(default=None, max_length=255,
                                      description="OpenRouter model id; empty string resets to the server default")
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_output_tokens: int | None = Field(default=None, ge=256, le=32000)
    timeout_seconds: float | None = Field(default=None, ge=10, le=600)
    preferences: dict[str, Any] | None = None


class OpenRouterKeyIn(BaseModel):
    api_key: str = Field(min_length=10, max_length=500, description="User's own OpenRouter API key")
    validate_key: bool = Field(default=True, description="Validate against OpenRouter before storing")


class OpenRouterKeyTestIn(BaseModel):
    api_key: str | None = Field(default=None, min_length=10, max_length=500,
                                description="Optional key to test without storing; defaults to the stored key")


class TavilyKeyIn(BaseModel):
    api_key: str = Field(min_length=10, max_length=500, description="User's own Tavily API key")
    validate_key: bool = Field(default=True, description="Validate against Tavily before storing")


class TavilyKeyTestIn(BaseModel):
    api_key: str | None = Field(default=None, min_length=10, max_length=500,
                                description="Optional key to test without storing; defaults to the stored key")


class KeyTestOut(BaseModel):
    valid: bool
    label: str | None = None
    limit: float | None = None
    usage: float | None = None
    limit_remaining: float | None = None
    is_free_tier: bool | None = None
    message: str


class AgentModelOverride(BaseModel):
    model: str | None = Field(default=None, max_length=255, description="null inherits the default model")
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_output_tokens: int | None = Field(default=None, ge=256, le=32000)
    timeout_seconds: float | None = Field(default=None, ge=10, le=600)


class AgentSettingOut(BaseModel):
    agent: AgentName
    recommended_tier: Literal["light", "strong"]
    recommended_model: str
    override: AgentModelOverride
    effective_model: str
    effective_temperature: float
    effective_max_output_tokens: int
    effective_timeout_seconds: float
    inherits_default: bool


class AgentSettingsOut(BaseModel):
    default_model: str
    agents: list[AgentSettingOut]
    warnings: dict[str, list[str]] = Field(default_factory=dict)


class AgentSettingsIn(BaseModel):
    agents: dict[AgentName, AgentModelOverride]
    validate_models: bool = Field(default=True, description="Reject model ids missing from the OpenRouter catalog")


class ModelOut(BaseModel):
    id: str
    name: str
    description: str | None = None
    context_length: int | None = None
    max_completion_tokens: int | None = None
    prompt_price_per_token: str | None = Field(default=None, description="USD per token, as string")
    completion_price_per_token: str | None = None
    supports_tools: bool
    supports_structured_outputs: bool
    supports_response_format: bool
    input_modalities: list[str]
    output_modalities: list[str]
    is_free: bool


class ModelCatalogOut(BaseModel):
    items: list[ModelOut]
    total: int
    recommended: dict[str, str]
    source: Literal["openrouter"] = "openrouter"


# --------------------------------------------------------------------------- conversations


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=255)


class ConversationPatch(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class ConversationOut(ApiModel):
    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int = 0
    last_investigation_status: InvestigationStatus | None = None


class ConversationPage(Page[ConversationOut]):
    pass


class MessageOut(ApiModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    role: MessageRole
    content: str
    investigation_id: uuid.UUID | None
    attachment_ids: list[uuid.UUID]
    created_at: datetime


class MessagePage(Page[MessageOut]):
    pass


class ConversationDetail(ConversationOut):
    recent_messages: list[MessageOut] = Field(default_factory=list)


class InvestigationOptions(BaseModel):
    max_research_retries: int | None = Field(default=None, ge=0, le=5)
    web_research: bool = Field(default=True, description="Allow external web research (Tavily) if configured")


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=50_000, description="Incident description or follow-up question")
    attachment_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    options: InvestigationOptions = Field(default_factory=InvestigationOptions)


class MessageAccepted(BaseModel):
    message_id: uuid.UUID
    investigation_id: uuid.UUID
    conversation_id: uuid.UUID
    status: InvestigationStatus
    events_url: str
    result_url: str
    investigation_url: str


# --------------------------------------------------------------------------- investigations


class InvestigationOut(ApiModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    user_id: uuid.UUID
    input_message_id: uuid.UUID | None
    status: InvestigationStatus
    severity: Severity | None
    title: str | None
    error_code: str | None
    error_message: str | None
    iteration_count: int
    duration_seconds: float | None
    cancel_requested: bool
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    has_result: bool = False


class InvestigationPage(Page[InvestigationOut]):
    pass


class CancelOut(BaseModel):
    investigation_id: uuid.UUID
    status: InvestigationStatus
    message: str


# ------------------------------------------------------------------------------ attachments


class AttachmentOut(ApiModel):
    id: uuid.UUID
    conversation_id: uuid.UUID | None
    original_filename: str
    safe_filename: str
    mime_type: str
    size_bytes: int
    sha256: str
    status: AttachmentStatus
    status_message: str | None
    line_count: int
    extracted_chars: int
    redaction_count: int
    created_at: datetime


# --------------------------------------------------------------------------- knowledge base


class KnowledgeDocumentOut(ApiModel):
    id: uuid.UUID
    scope: DocumentScope
    owner_id: uuid.UUID | None
    title: str
    technology: str | None
    category: str | None
    source_url: str | None
    product_version: str | None
    error_codes: list[str]
    original_filename: str | None
    mime_type: str | None
    size_bytes: int
    status: IndexingStatus
    status_message: str | None
    chunk_count: int
    embedding_model: str | None
    created_at: datetime
    updated_at: datetime
    indexed_at: datetime | None


class KnowledgeDocumentPage(Page[KnowledgeDocumentOut]):
    pass


class ChunkOut(BaseModel):
    chunk_id: str
    chunk_index: int
    text: str
    error_codes: list[str]


class KnowledgeDocumentDetail(KnowledgeDocumentOut):
    chunks: list[ChunkOut] = Field(default_factory=list, description="First chunks (inspect)")


class KnowledgeSearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    additional_queries: list[str] = Field(default_factory=list, max_length=4)
    top_k: int = Field(default=5, ge=1, le=20)
    technology: str | None = Field(default=None, max_length=100)
    category: str | None = Field(default=None, max_length=100)
    include_system: bool = True
    include_private: bool = True
    rerank: bool = True
    min_score: float | None = Field(default=None, ge=0.0, le=1.0)


class SearchHit(BaseModel):
    chunk_id: str
    document_id: uuid.UUID
    title: str
    text: str
    scope: DocumentScope
    technology: str | None
    category: str | None
    source_url: str | None
    product_version: str | None
    error_codes: list[str]
    fused_score: float = Field(description="Reciprocal-rank-fusion score (ordering only)")
    rerank_score: float | None = Field(description="Normalised cross-encoder relevance (0-1), not a probability")
    matched_by: list[Literal["vector", "keyword", "error_code"]]


class SearchStatsOut(BaseModel):
    queries: int
    vector_hits: int
    keyword_hits: int
    code_hits: int
    fused_candidates: int
    duplicates_removed: int
    below_threshold: int
    returned: int
    reranker: str
    duration_ms: int


class KnowledgeSearchOut(BaseModel):
    hits: list[SearchHit]
    stats: SearchStatsOut


class KnowledgeStatsOut(BaseModel):
    documents_total: int
    documents_by_status: dict[str, int]
    documents_by_scope: dict[str, int]
    documents_by_technology: dict[str, int]
    chunks_total: int
    chunks_accessible: int
    embedding_model: str
    rerank_model: str
    chunk_size: int
    chunk_overlap: int


# ---------------------------------------------------------------------------------- webhooks


class WebhookCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    url: AnyHttpUrl = Field(description="Destination URL. Slack incoming webhook URLs are write-only.")
    kind: Literal["generic", "slack"] = "generic"
    enabled: bool = True
    signing_secret: str | None = Field(default=None, min_length=8, max_length=500,
                                       description="Optional HMAC-SHA256 signing secret (write-only)")

    @field_validator("url")
    @classmethod
    def _len(cls, v: AnyHttpUrl) -> AnyHttpUrl:
        if len(str(v)) > 2048:
            raise ValueError("URL too long")
        return v


class WebhookPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    url: AnyHttpUrl | None = Field(default=None, description="Replacement URL. Slack URLs are write-only.")
    enabled: bool | None = None
    signing_secret: str | None = Field(default=None, max_length=500,
                                       description="Set a new secret; empty string removes it")


class WebhookOut(ApiModel):
    id: uuid.UUID
    name: str
    url: str = Field(description="Destination URL for generic webhooks, host origin for Slack.")
    kind: Literal["generic", "slack"]
    enabled: bool
    has_signing_secret: bool
    created_at: datetime
    updated_at: datetime


class WebhookPage(Page[WebhookOut]):
    pass


class WebhookDeliveryOut(ApiModel):
    id: uuid.UUID
    webhook_id: uuid.UUID
    investigation_id: uuid.UUID | None
    event_id: str
    event_type: str
    attempt: int
    status: DeliveryStatus
    http_status: int | None
    error_message: str | None
    duration_ms: int | None
    attempted_at: datetime


class WebhookDeliveryPage(Page[WebhookDeliveryOut]):
    pass


class WebhookSendOut(BaseModel):
    event_id: str
    status: DeliveryStatus
    attempts: int
    http_status: int | None
    deliveries: list[WebhookDeliveryOut]
