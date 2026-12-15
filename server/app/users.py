from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import User

_hasher = PasswordHasher()  # argon2id by default
_DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def burn_verify(password: str) -> None:
    """Spend the same time as a real check so unknown emails are not detectable by timing."""
    verify_password(_DUMMY_HASH, password)


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    return (await db.execute(select(User).where(User.email == email.lower()))).scalar_one_or_none()


async def create_user(db: AsyncSession, email: str, password: str, role: str = "player") -> User:
    user = User(email=email.lower(), password_hash=hash_password(password), role=role)
    db.add(user)
    await db.commit()
    return user
