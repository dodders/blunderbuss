"""The migration chain must produce exactly the schema the models declare."""

import sqlite3
from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

from alembic import command
from app import models  # noqa: F401
from app.db import Base

SERVER = Path(__file__).resolve().parents[1]


def test_migrations_match_models(tmp_path: Path) -> None:
    db = tmp_path / "m.db"
    cfg = Config(str(SERVER / "alembic.ini"))
    cfg.set_main_option("script_location", str(SERVER / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db}")
    command.upgrade(cfg, "head")

    names = {r[0] for r in sqlite3.connect(db).execute("select name from sqlite_master")}
    assert {
        "users",
        "invites",
        "sessions",
        "user_settings",
        "position_cache",
    } <= names
    assert not {"games", "reviews", "review_moves", "share_links", "move_notes"} & names

    engine = create_engine(f"sqlite:///{db}")
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []
