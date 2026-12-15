"""reviews, review_moves, position_cache

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa

from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.create_table(
        "reviews",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("game_id", sa.Integer, sa.ForeignKey("games.id"), nullable=False, index=True),
        sa.Column("engine_version", sa.String(64), nullable=False),
        sa.Column("preset", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("accuracy_white", sa.Float),
        sa.Column("accuracy_black", sa.Float),
        sa.Column("thresholds_json", sa.JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "review_moves",
        sa.Column("review_id", sa.Integer, sa.ForeignKey("reviews.id"), primary_key=True),
        sa.Column("ply", sa.Integer, primary_key=True),
        sa.Column("san", sa.String(16), nullable=False),
        sa.Column("uci", sa.String(8), nullable=False),
        sa.Column("fen_before", sa.String(100), nullable=False),
        sa.Column("eval_before", sa.JSON, nullable=False),
        sa.Column("eval_after", sa.JSON, nullable=False),
        sa.Column("best_uci", sa.String(8)),
        sa.Column("best_pv", sa.JSON, nullable=False),
        sa.Column("threat_pv", sa.JSON, nullable=False),
        sa.Column("win_loss", sa.Float, nullable=False),
        sa.Column("classification", sa.String(16), nullable=False),
        sa.Column("motifs", sa.JSON, nullable=False),
        sa.Column("explanation", sa.Text, nullable=False),
        sa.Column("facts", sa.JSON, nullable=False),
    )
    op.create_table(
        "position_cache",
        sa.Column("fen", sa.String(100), primary_key=True),
        sa.Column("engine_version", sa.String(64), primary_key=True),
        sa.Column("depth", sa.Integer, primary_key=True),
        sa.Column("multipv", sa.Integer, primary_key=True),
        sa.Column("lines_json", sa.JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("position_cache")
    op.drop_table("review_moves")
    op.drop_table("reviews")
