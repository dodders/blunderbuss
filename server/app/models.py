from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def now() -> datetime:
    return datetime.now(UTC)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="player")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Invite(Base):
    __tablename__ = "invites"

    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), default=None)


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    user_agent: Mapped[str] = mapped_column(String(512), default="")


class Game(Base):
    __tablename__ = "games"
    __table_args__ = (UniqueConstraint("user_id", "dedupe_hash"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    source: Mapped[str] = mapped_column(String(16))  # pgn | lichess | chesscom
    source_game_id: Mapped[str | None] = mapped_column(String(64), default=None)
    pgn: Mapped[str] = mapped_column(Text)
    white: Mapped[str] = mapped_column(String(128))
    black: Mapped[str] = mapped_column(String(128))
    white_elo: Mapped[int | None] = mapped_column(Integer, default=None)
    black_elo: Mapped[int | None] = mapped_column(Integer, default=None)
    result: Mapped[str] = mapped_column(String(16))
    time_control: Mapped[str | None] = mapped_column(String(32), default=None)
    eco: Mapped[str | None] = mapped_column(String(8), default=None)
    opening: Mapped[str | None] = mapped_column(String(128), default=None)
    played_at: Mapped[date | None] = mapped_column(Date, default=None)
    dedupe_hash: Mapped[str] = mapped_column(String(64))
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    note: Mapped[str] = mapped_column(Text, default="")
    collection: Mapped[str | None] = mapped_column(String(64), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Review(Base):
    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id"), index=True)
    engine_version: Mapped[str] = mapped_column(String(64), default="")
    preset: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="queued")  # queued|running|done|failed
    accuracy_white: Mapped[float | None] = mapped_column(Float, default=None)
    accuracy_black: Mapped[float | None] = mapped_column(Float, default=None)
    thresholds_json: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ReviewMove(Base):
    __tablename__ = "review_moves"

    review_id: Mapped[int] = mapped_column(ForeignKey("reviews.id"), primary_key=True)
    ply: Mapped[int] = mapped_column(Integer, primary_key=True)  # 1-based
    san: Mapped[str] = mapped_column(String(16))
    uci: Mapped[str] = mapped_column(String(8))
    fen_before: Mapped[str] = mapped_column(String(100))
    eval_before: Mapped[dict[str, int]] = mapped_column(JSON)  # {"cp": n} or {"mate": n}, White POV
    eval_after: Mapped[dict[str, int]] = mapped_column(JSON)
    best_uci: Mapped[str | None] = mapped_column(String(8), default=None)
    best_pv: Mapped[list[str]] = mapped_column(JSON, default=list)
    threat_pv: Mapped[list[str]] = mapped_column(JSON, default=list)
    win_loss: Mapped[float] = mapped_column(Float, default=0.0)
    classification: Mapped[str] = mapped_column(String(16))
    motifs: Mapped[list[dict[str, object]]] = mapped_column(JSON, default=list)
    explanation: Mapped[str] = mapped_column(Text, default="")
    facts: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)


class PositionCache(Base):
    __tablename__ = "position_cache"

    fen: Mapped[str] = mapped_column(String(100), primary_key=True)
    engine_version: Mapped[str] = mapped_column(String(64), primary_key=True)
    depth: Mapped[int] = mapped_column(Integer, primary_key=True)
    multipv: Mapped[int] = mapped_column(Integer, primary_key=True)
    lines_json: Mapped[list[dict[str, object]]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ShareLink(Base):
    __tablename__ = "share_links"

    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    review_id: Mapped[int] = mapped_column(ForeignKey("reviews.id"), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class MoveNote(Base):
    __tablename__ = "move_notes"

    game_id: Mapped[int] = mapped_column(ForeignKey("games.id"), primary_key=True)
    ply: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    text: Mapped[str] = mapped_column(Text)


class UserSettings(Base):
    __tablename__ = "user_settings"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class LinkedAccount(Base):
    __tablename__ = "linked_accounts"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    provider: Mapped[str] = mapped_column(String(16), primary_key=True)
    username: Mapped[str] = mapped_column(String(64))
    api_token_enc: Mapped[str | None] = mapped_column(Text, default=None)
    auto_sync: Mapped[bool] = mapped_column(Boolean, default=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
