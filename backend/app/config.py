"""Application configuration loaded from environment variables (and an optional .env file)."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

APP_VERSION = "0.1.0"


def _split_csv(value: object) -> object:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Application -------------------------------------------------------
    app_name: str = "IncidentPilot AI"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_version: str = APP_VERSION
    enable_api_docs: bool = True
    log_level: str = "INFO"
    log_format: Literal["json", "console"] = "json"
    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)
    request_timeout_seconds: float = 60.0

    # --- Database ----------------------------------------------------------
    database_url: str = ""
    database_ssl_mode: Literal["disable", "allow", "prefer", "require", "verify-ca", "verify-full"] | None = None
    database_ssl_root_cert: str | None = None
    database_pool_size: int = 5
    database_max_overflow: int = 5
    database_pool_timeout_seconds: float = 30.0
    database_pool_recycle_seconds: int = 1800
    database_use_null_pool: bool = False
    database_disable_prepared_statements: bool | None = None
    database_echo: bool = False

    # --- Authentication (Better Auth JWT plugin) ------------------------------
    auth_issuer: str = ""
    auth_jwks_url: str = ""
    auth_audience: str = ""
    auth_jwt_secret: SecretStr | None = None  # optional HS256 shared secret (local/staging smoke tests only)
    auth_leeway_seconds: int = 30
    auth_allow_query_token_for_sse: bool = True

    # --- Secrets -------------------------------------------------------------
    app_encryption_key: SecretStr | None = None

    # --- OpenRouter ----------------------------------------------------------
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_app_url: str = ""
    openrouter_timeout_seconds: float = 90.0
    openrouter_max_retries: int = 2
    openrouter_catalog_ttl_seconds: int = 3600
    default_model: str = ""
    recommended_light_model: str = "openai/gpt-4o-mini"
    recommended_strong_model: str = "anthropic/claude-sonnet-4.5"
    default_temperature: float = 0.1
    default_max_output_tokens: int = 4096

    # --- Web research (Tavily) ------------------------------------------------
    tavily_api_key: SecretStr | None = None
    tavily_base_url: str = "https://api.tavily.com"
    tavily_timeout_seconds: float = 20.0
    tavily_max_results: int = 5
    tavily_search_depth: Literal["basic", "advanced"] = "basic"
    tavily_extract_top_n: int = 1
    web_research_enabled: bool = True

    # --- Storage / models ----------------------------------------------------
    lancedb_path: str = "/data/lancedb"
    attachment_storage_path: str = "/data/attachments"
    hf_home: str = "/data/model-cache"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_backend: Literal["sentence-transformers", "hash"] = "sentence-transformers"
    embedding_device: str = "cpu"
    embedding_batch_size: int = 32
    rerank_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    rerank_backend: Literal["cross-encoder", "lexical", "none"] = "cross-encoder"
    preload_models: bool = False

    # --- RAG -----------------------------------------------------------------
    rag_chunk_size: int = 512
    rag_chunk_overlap: int = 50
    rag_retrieval_top_k: int = 10
    rag_final_top_k: int = 5
    rag_max_queries: int = 5
    rag_rrf_k: int = 60
    rag_min_relevance_score: float = 0.02
    rag_dedup_jaccard_threshold: float = 0.85
    investigation_evidence_top_k: int = 8
    evidence_excerpt_chars: int = 1500

    # --- Investigations / jobs -----------------------------------------------
    max_research_retries: int = 2
    max_concurrent_investigations: int = 3
    max_concurrent_ingestions: int = 1
    investigation_timeout_seconds: float = 900.0
    conversation_history_messages: int = 6
    conversation_context_max_chars: int = 4000

    # --- Attachments -----------------------------------------------------------
    max_upload_size_mb: int = 20
    attachment_digest_max_chars: int = 12000
    attachment_max_extracted_chars: int = 2_000_000

    # --- Webhooks --------------------------------------------------------------
    webhook_timeout_seconds: float = 10.0
    webhook_max_attempts: int = 2
    webhook_allow_http: bool = True
    webhook_allow_private_destinations: bool = False

    # --- SSE -----------------------------------------------------------------
    sse_heartbeat_seconds: float = 15.0
    sse_retry_ms: int = 3000

    # --- Observability -----------------------------------------------------------
    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "incidentpilot"

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def _parse_origins(cls, value: object) -> object:
        return _split_csv(value)

    @field_validator("tavily_api_key", "langsmith_api_key", "auth_jwt_secret", "app_encryption_key", mode="before")
    @classmethod
    def _empty_secret_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def _validate(self) -> Settings:
        if self.rag_chunk_overlap >= self.rag_chunk_size:
            raise ValueError("RAG_CHUNK_OVERLAP must be smaller than RAG_CHUNK_SIZE")
        if self.max_research_retries < 0 or self.max_research_retries > 5:
            raise ValueError("MAX_RESEARCH_RETRIES must be between 0 and 5")
        if self.max_concurrent_investigations < 1:
            raise ValueError("MAX_CONCURRENT_INVESTIGATIONS must be >= 1")
        return self

    # ------------------------------------------------------------------
    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def effective_default_model(self) -> str:
        return self.default_model.strip() or self.recommended_light_model

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def tavily_configured(self) -> bool:
        return self.web_research_enabled and self.tavily_api_key is not None

    def production_problems(self) -> list[str]:
        """Configuration errors that must stop the service from starting in production."""
        problems: list[str] = []
        if not self.database_url:
            problems.append("DATABASE_URL is required")
        if not self.auth_issuer:
            problems.append("AUTH_ISSUER is required")
        if not self.auth_audience:
            problems.append("AUTH_AUDIENCE is required")
        if not (self.auth_jwks_url or self.auth_jwt_secret):
            problems.append("AUTH_JWKS_URL (or AUTH_JWT_SECRET) is required")
        if self.app_encryption_key is None:
            problems.append("APP_ENCRYPTION_KEY is required")
        if self.embedding_backend == "hash":
            problems.append("EMBEDDING_BACKEND=hash is a test-only backend")
        if "*" in self.cors_allowed_origins:
            problems.append("CORS_ALLOWED_ORIGINS must not contain '*' in production")
        return problems

    def apply_process_environment(self) -> None:
        """Export settings that third-party libraries read from os.environ."""
        os.environ.setdefault("HF_HOME", self.hf_home)
        os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
        if self.langsmith_tracing and self.langsmith_api_key:
            os.environ["LANGSMITH_TRACING"] = "true"
            os.environ["LANGSMITH_API_KEY"] = self.langsmith_api_key.get_secret_value()
            os.environ.setdefault("LANGSMITH_PROJECT", self.langsmith_project)
        else:
            os.environ["LANGSMITH_TRACING"] = "false"


@lru_cache
def get_settings() -> Settings:
    return Settings()
