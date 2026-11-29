"""per-user Tavily key (BYOK)

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-29 10:00:00
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('user_settings', sa.Column('encrypted_tavily_key', sa.Text(), nullable=True))
    op.add_column('user_settings', sa.Column('tavily_key_hint', sa.String(length=32), nullable=True))
    op.add_column('user_settings', sa.Column('tavily_key_validated_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('user_settings', 'tavily_key_validated_at')
    op.drop_column('user_settings', 'tavily_key_hint')
    op.drop_column('user_settings', 'encrypted_tavily_key')
