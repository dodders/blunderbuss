"""Server admin commands. Bootstrap the first owner with:

OWNER_PASSWORD=... python -m app.cli create-owner you@example.com
"""

import asyncio
import getpass
import os
import sys

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from .config import get_settings
from .users import create_user, get_user_by_email


async def create_owner(email: str, password: str) -> None:
    engine = create_async_engine(get_settings().database_url)
    async with async_sessionmaker(engine)() as db:
        if await get_user_by_email(db, email):
            raise SystemExit(f"{email} already exists")
        await create_user(db, email, password, "owner")
    await engine.dispose()


def main(argv: list[str]) -> None:
    if len(argv) != 3 or argv[1] != "create-owner":
        raise SystemExit("usage: python -m app.cli create-owner EMAIL")
    password = os.environ.get("OWNER_PASSWORD") or getpass.getpass("Password: ")
    if len(password) < 10:
        raise SystemExit("password must be at least 10 characters")
    asyncio.run(create_owner(argv[2], password))
    print(f"Created owner {argv[2]}")


if __name__ == "__main__":
    main(sys.argv)
