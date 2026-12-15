import hashlib
import hmac
import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from .config import Settings
from .db import get_db
from .models import Invite, Session, User
from .users import burn_verify, create_user, get_user_by_email, verify_password

COOKIE = "session"
router = APIRouter()
Db = Annotated[AsyncSession, Depends(get_db)]


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def csrf_token(settings: Settings, session_id: str) -> str:
    return hmac.new(settings.secret_key.encode(), session_id.encode(), "sha256").hexdigest()


class LoginLimiter:
    """In-memory failure counter per email. Fine for one API process and a handful of users."""

    def __init__(self, max_failures: int, window_s: int) -> None:
        self.max, self.window = max_failures, window_s
        self.failures: dict[str, list[float]] = {}

    def _recent(self, key: str) -> list[float]:
        cutoff = time.monotonic() - self.window
        recent = [t for t in self.failures.get(key, []) if t > cutoff]
        self.failures[key] = recent
        return recent

    def locked(self, key: str) -> bool:
        return len(self._recent(key)) >= self.max

    def fail(self, key: str) -> None:
        self._recent(key).append(time.monotonic())

    def reset(self, key: str) -> None:
        self.failures.pop(key, None)


class UserOut(BaseModel):
    id: int
    email: str
    role: str
    csrf_token: str


async def _start_session(
    request: Request, response: Response, db: AsyncSession, user: User
) -> UserOut:
    settings = _settings(request)
    raw = secrets.token_urlsafe(32)
    sid = _sha(raw)
    expires = datetime.now(UTC) + timedelta(days=settings.session_days)
    db.add(
        Session(
            id=sid,
            user_id=user.id,
            expires_at=expires,
            user_agent=request.headers.get("user-agent", "")[:512],
        )
    )
    await db.commit()
    response.set_cookie(
        COOKIE,
        raw,
        max_age=settings.session_days * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return UserOut(
        id=user.id, email=user.email, role=user.role, csrf_token=csrf_token(settings, sid)
    )


async def current_session(request: Request, db: Db) -> tuple[User, str]:
    raw = request.cookies.get(COOKIE)
    if not raw:
        raise HTTPException(401, "Not logged in")
    sid = _sha(raw)
    row = (
        await db.execute(select(Session, User).join(User).where(Session.id == sid))
    ).one_or_none()
    if row is None or _aware(row[0].expires_at) <= datetime.now(UTC):
        raise HTTPException(401, "Not logged in")
    return row[1], sid


Authed = Annotated[tuple[User, str], Depends(current_session)]


async def require_csrf(request: Request, authed: Authed) -> None:
    supplied = request.headers.get("x-csrf-token", "")
    expected = csrf_token(_settings(request), authed[1])
    if not hmac.compare_digest(supplied, expected):
        raise HTTPException(403, "Missing or invalid CSRF token")


async def require_owner(authed: Authed, _: Annotated[None, Depends(require_csrf)]) -> User:
    if authed[0].role != "owner":
        raise HTTPException(403, "Owner only")
    return authed[0]


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=1024)


@router.post("/auth/login")
async def login(body: LoginIn, request: Request, response: Response, db: Db) -> UserOut:
    limiter: LoginLimiter = request.app.state.limiter
    key = body.email.lower()
    if limiter.locked(key):
        raise HTTPException(429, "Too many failed attempts; try again later")
    user = await get_user_by_email(db, body.email)
    if user is None:
        burn_verify(body.password)
    if user is None or not verify_password(user.password_hash, body.password):
        limiter.fail(key)
        raise HTTPException(401, "Invalid email or password")
    limiter.reset(key)
    return await _start_session(request, response, db, user)


@router.post("/auth/logout", status_code=204)
async def logout(authed: Authed, _: Annotated[None, Depends(require_csrf)], db: Db) -> Response:
    session = await db.get(Session, authed[1])
    if session is not None:
        await db.delete(session)
        await db.commit()
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path="/")
    return response


@router.get("/me")
async def me(request: Request, authed: Authed) -> UserOut:
    user, sid = authed
    return UserOut(
        id=user.id,
        email=user.email,
        role=user.role,
        csrf_token=csrf_token(_settings(request), sid),
    )


class InviteOut(BaseModel):
    token: str
    expires_at: datetime


@router.post("/invites", status_code=201)
async def create_invite(
    request: Request, owner: Annotated[User, Depends(require_owner)], db: Db
) -> InviteOut:
    raw = secrets.token_urlsafe(32)
    expires = datetime.now(UTC) + timedelta(days=_settings(request).invite_days)
    db.add(Invite(token=_sha(raw), created_by=owner.id, expires_at=expires))
    await db.commit()
    return InviteOut(token=raw, expires_at=expires)


class RegisterIn(BaseModel):
    token: str = Field(max_length=256)
    email: EmailStr
    password: str = Field(min_length=10, max_length=1024)


@router.post("/auth/register", status_code=201)
async def register(body: RegisterIn, request: Request, response: Response, db: Db) -> UserOut:
    invalid = HTTPException(400, "Invalid or expired invite")
    invite = await db.get(Invite, _sha(body.token))
    if (
        invite is None
        or invite.used_by is not None
        or _aware(invite.expires_at) <= datetime.now(UTC)
    ):
        raise invalid
    if await get_user_by_email(db, body.email) is not None:
        raise HTTPException(400, "That email is already registered")
    try:
        user = await create_user(db, body.email, body.password, "player")
    except IntegrityError:
        await db.rollback()
        raise HTTPException(400, "That email is already registered") from None
    invite.used_by = user.id
    await db.commit()
    return await _start_session(request, response, db, user)
