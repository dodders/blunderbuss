"""user_settings, linked_accounts

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa

from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    op.create_table(
        "user_settings",
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("data", sa.JSON, nullable=False),
    )
    op.create_table(
        "linked_accounts",
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("provider", sa.String(16), primary_key=True),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("api_token_enc", sa.Text),
        sa.Column("auto_sync", sa.Boolean, nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True)),
    )


def downgrade() -> None:
    op.drop_table("linked_accounts")
    op.drop_table("user_settings")
