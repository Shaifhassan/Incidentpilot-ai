"""Context variables propagated into structured logs."""

from __future__ import annotations

from contextvars import ContextVar

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
user_id_var: ContextVar[str | None] = ContextVar("user_id", default=None)
investigation_id_var: ContextVar[str | None] = ContextVar("investigation_id", default=None)
