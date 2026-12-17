"""Per-user preferences."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from .auth import Authed, Db, require_csrf
from .config import get_settings as server_settings
from .models import UserSettings

router = APIRouter()
Csrf = Annotated[None, Depends(require_csrf)]


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_preset: Literal["quick", "standard", "deep"] = Field(
        default_factory=lambda: server_settings().default_preset
    )
    board_theme: str = Field(default="brown", max_length=32)
    piece_set: str = Field(default="cburnett", max_length=32)
    sound: bool = True
    show_arrows: bool = True
    show_badges: bool = True


class PreferencesPatch(BaseModel):
    """Same fields, all optional: only the ones sent change."""

    model_config = ConfigDict(extra="forbid")

    default_preset: Literal["quick", "standard", "deep"] | None = None
    board_theme: str | None = Field(default=None, max_length=32)
    piece_set: str | None = Field(default=None, max_length=32)
    sound: bool | None = None
    show_arrows: bool | None = None
    show_badges: bool | None = None


class SettingsIn(BaseModel):
    preferences: PreferencesPatch


async def load_preferences(db: Db, user_id: int) -> Preferences:
    row = await db.get(UserSettings, user_id)
    return Preferences(**(row.data if row else {}))


async def _settings_json(db: Db, user_id: int) -> dict[str, Any]:
    prefs = await load_preferences(db, user_id)
    return {"preferences": prefs.model_dump()}


@router.get("/settings")
async def get_settings(authed: Authed, db: Db) -> dict[str, Any]:
    return await _settings_json(db, authed[0].id)


@router.put("/settings")
async def put_settings(body: SettingsIn, authed: Authed, _: Csrf, db: Db) -> dict[str, Any]:
    row = await db.get(UserSettings, authed[0].id)
    merged = {**(row.data if row else {}), **body.preferences.model_dump(exclude_none=True)}
    if row:
        row.data = merged
    else:
        db.add(UserSettings(user_id=authed[0].id, data=merged))
    await db.commit()
    return await _settings_json(db, authed[0].id)
