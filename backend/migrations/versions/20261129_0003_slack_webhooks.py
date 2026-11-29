"""Add Slack webhook destinations.

Revision ID: 0003
Revises: 0002
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("webhook_configs", sa.Column("kind", sa.String(16), server_default="generic", nullable=False))
    op.add_column("webhook_configs", sa.Column("encrypted_url", sa.Text(), nullable=True))


def downgrade() -> None:
    op.execute("UPDATE webhook_configs SET enabled = false WHERE kind = 'slack'")
    op.drop_column("webhook_configs", "encrypted_url")
    op.drop_column("webhook_configs", "kind")
