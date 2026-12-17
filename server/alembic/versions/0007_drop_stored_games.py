"""drop stored games, reviews, share links, notes and linked accounts

Games are analysed one at a time and never stored. Only users, invites, sessions, settings and
the position cache remain.

Revision ID: 0007
Revises: 0006
"""

from alembic import op

revision = "0007"
down_revision = "0006"

DROPPED = ("share_links", "move_notes", "review_moves", "reviews", "linked_accounts", "games")


def upgrade() -> None:
    for table in DROPPED:
        op.drop_table(table)


def downgrade() -> None:
    raise NotImplementedError("stored games are gone; restore from a backup")
