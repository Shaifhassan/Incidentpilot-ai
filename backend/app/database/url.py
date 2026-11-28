"""Translate a libpq-style DATABASE_URL into SQLAlchemy + asyncpg engine arguments.

Supports NeonDB (``sslmode=require&channel_binding=require``), Supabase direct/session/transaction
poolers (pgbouncer on port 6543 needs prepared statements disabled), Railway and self-hosted
PostgreSQL without code changes.
"""

from __future__ import annotations

import ssl
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy.pool import NullPool

from app.config import Settings

# libpq parameters asyncpg does not understand as DSN query arguments.
_LIBPQ_ONLY = {"sslmode", "sslrootcert", "sslcert", "sslkey", "channel_binding", "pgbouncer", "connect_timeout"}


@dataclass(slots=True)
class EngineConfig:
    url: str
    connect_args: dict[str, Any] = field(default_factory=dict)
    engine_kwargs: dict[str, Any] = field(default_factory=dict)
    ssl_mode: str = "disable"
    is_sqlite: bool = False


def _normalize_scheme(url: str) -> str:
    for prefix in ("postgres://", "postgresql://", "postgresql+psycopg2://", "postgresql+psycopg://"):
        if url.startswith(prefix):
            return "postgresql+asyncpg://" + url[len(prefix):]
    return url


def _ssl_context(mode: str, root_cert: str | None) -> ssl.SSLContext | bool | str:
    if mode in ("disable",):
        return False
    if mode in ("allow", "prefer"):
        return mode  # asyncpg accepts these strings directly
    if mode == "require":
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    ctx = ssl.create_default_context(cafile=root_cert) if root_cert else ssl.create_default_context()
    if mode == "verify-ca":
        ctx.check_hostname = False
    return ctx


def build_engine_config(settings: Settings, url: str | None = None) -> EngineConfig:
    raw = (url or settings.database_url).strip()
    if not raw:
        raise ValueError("DATABASE_URL is not configured")
    raw = _normalize_scheme(raw)

    if raw.startswith("sqlite"):
        return EngineConfig(url=raw, is_sqlite=True, connect_args={}, engine_kwargs={"poolclass": NullPool})

    parts = urlsplit(raw)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    url_ssl_mode = query.get("sslmode") or ("require" if query.get("ssl") in ("true", "require") else None)
    query.pop("ssl", None)
    root_cert = query.get("sslrootcert") or settings.database_ssl_root_cert
    pgbouncer = query.get("pgbouncer", "").lower() == "true"
    for key in _LIBPQ_ONLY:
        query.pop(key, None)
    clean_url = urlunsplit(parts._replace(query=urlencode(query)))

    host = (parts.hostname or "").lower()
    local = host in ("localhost", "127.0.0.1", "::1", "db", "postgres") or host.endswith(".local")
    ssl_mode = settings.database_ssl_mode or url_ssl_mode or ("disable" if local else "require")

    connect_args: dict[str, Any] = {"ssl": _ssl_context(ssl_mode, root_cert)}
    connect_args["server_settings"] = {"application_name": "incidentpilot-api"}

    disable_prepared = settings.database_disable_prepared_statements
    if disable_prepared is None:
        disable_prepared = pgbouncer or parts.port == 6543 or "pooler" in host
    if disable_prepared:
        connect_args["statement_cache_size"] = 0
        connect_args["prepared_statement_cache_size"] = 0

    engine_kwargs: dict[str, Any] = {"pool_pre_ping": True}
    if settings.database_use_null_pool:
        engine_kwargs["poolclass"] = NullPool
    else:
        engine_kwargs.update(
            pool_size=settings.database_pool_size,
            max_overflow=settings.database_max_overflow,
            pool_timeout=settings.database_pool_timeout_seconds,
            pool_recycle=settings.database_pool_recycle_seconds,
        )
    return EngineConfig(url=clean_url, connect_args=connect_args, engine_kwargs=engine_kwargs, ssl_mode=ssl_mode)
