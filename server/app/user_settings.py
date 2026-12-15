"""Per-user preferences and linked Lichess / Chess.com accounts."""

import re
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from .auth import Authed, Db, require_csrf
from .models import LinkedAccount, UserSettings
from .secrets import encrypt

router = APIRouter()
Csrf = Annotated[None, Depends(require_csrf)]
PROVIDERS = ("lichess", "chesscom")
_USERNAME = re.compile(r"^[A-Za-z0-9_-]{2,30}$")


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_preset: Literal["quick", "standard", "deep"] = "standard"
    auto_review: Literal["off", "new"] = "off"
    board_theme: str = Field(default="brown", max_length=32)
    piece_set: str = Field(default="cburnett", max_length=32)
    sound: bool = True
    show_arrows: bool = True
    show_badges: bool = True


class PreferencesPatch(BaseModel):
    """Same fields, all optional: only the ones sent change."""

    model_config = ConfigDict(extra="forbid")

    default_preset: Literal["quick", "standard", "deep"] | None = None
    auto_review: Literal["off", "new"] | None = None
    board_theme: str | None = Field(default=None, max_length=32)
    piece_set: str | None = Field(default=None, max_length=32)
    sound: bool | None = None
    show_arrows: bool | None = None
    show_badges: bool | None = None


class SettingsIn(BaseModel):
    preferences: PreferencesPatch


class AccountIn(BaseModel):
    username: str
    api_token: str | None = Field(default=None, max_length=200)  # "" removes it
    auto_sync: bool = False


async def load_preferences(db: Db, user_id: int) -> Preferences:
    row = await db.get(UserSettings, user_id)
    return Preferences(**(row.data if row else {}))


def _account_json(a: LinkedAccount) -> dict[str, Any]:
    return {
        "provider": a.provider,
        "username": a.username,
        "has_token": bool(a.api_token_enc),
        "auto_sync": a.auto_sync,
        "last_synced_at": a.last_synced_at.isoformat() if a.last_synced_at else None,
    }


async def _settings_json(db: Db, user_id: int) -> dict[str, Any]:
    prefs = await load_preferences(db, user_id)
    rows = (
        (await db.execute(select(LinkedAccount).where(LinkedAccount.user_id == user_id)))
        .scalars()
        .all()
    )
    accounts: dict[str, Any] = dict.fromkeys(PROVIDERS)
    for a in rows:
        accounts[a.provider] = _account_json(a)
    return {"preferences": prefs.model_dump(), "accounts": accounts}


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


@router.put("/settings/accounts/{provider}")
async def link_account(
    provider: str, body: AccountIn, request: Request, authed: Authed, _: Csrf, db: Db
) -> dict[str, Any]:
    if provider not in PROVIDERS:
        raise HTTPException(404, "Unknown provider")
    if not _USERNAME.match(body.username):
        raise HTTPException(422, "Invalid username")
    if provider == "chesscom" and body.api_token is not None:
        raise HTTPException(422, "Chess.com does not use a personal token")
    user_id = authed[0].id
    acct = await db.get(LinkedAccount, (user_id, provider))
    if acct is None:
        acct = LinkedAccount(user_id=user_id, provider=provider, username=body.username)
        db.add(acct)
    elif acct.username.lower() != body.username.lower():
        acct.last_synced_at = None  # a different player: start the history over
    acct.username = body.username
    acct.auto_sync = body.auto_sync
    if body.api_token is not None:
        key = request.app.state.settings.secret_key
        acct.api_token_enc = encrypt(key, body.api_token) if body.api_token else None
    await db.commit()
    return _account_json(acct)


@router.delete("/settings/accounts/{provider}", status_code=204)
async def unlink_account(provider: str, authed: Authed, _: Csrf, db: Db) -> None:
    acct = await db.get(LinkedAccount, (authed[0].id, provider))
    if acct is None:
        raise HTTPException(404, "Account is not linked")
    await db.delete(acct)
    await db.commit()
