"""Async Alembic environment. Uses DATABASE_URL with the same TLS/pooler handling as the app."""

from __future__ import annotations

import asyncio
import os

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

import app.models  # noqa: F401  (register models)
from app.config import Settings
from app.database.base import Base
from app.database.url import build_engine_config

config = context.config
target_metadata = Base.metadata


def _engine_config():
    settings = Settings()
    url = config.get_main_option("sqlalchemy.url") or os.environ.get("DATABASE_URL") or settings.database_url
    return build_engine_config(settings, url)


def run_migrations_offline() -> None:
    cfg = _engine_config()
    context.configure(url=cfg.url, target_metadata=target_metadata, literal_binds=True, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def _do_run(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    cfg = _engine_config()
    engine = create_async_engine(cfg.url, connect_args=cfg.connect_args, poolclass=NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(_do_run)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
