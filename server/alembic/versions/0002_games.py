"""games

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.create_table(
        "games",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("source_game_id", sa.String(64)),
        sa.Column("pgn", sa.Text, nullable=False),
        sa.Column("white", sa.String(128), nullable=False),
        sa.Column("black", sa.String(128), nullable=False),
        sa.Column("white_elo", sa.Integer),
        sa.Column("black_elo", sa.Integer),
        sa.Column("result", sa.String(16), nullable=False),
        sa.Column("time_control", sa.String(32)),
        sa.Column("eco", sa.String(8)),
        sa.Column("opening", sa.String(128)),
        sa.Column("played_at", sa.Date),
        sa.Column("dedupe_hash", sa.String(64), nullable=False),
        sa.Column("tags", sa.JSON, nullable=False),
        sa.Column("note", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "dedupe_hash"),
    )


def downgrade() -> None:
    op.drop_table("games")
