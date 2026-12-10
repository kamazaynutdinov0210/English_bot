"""Admin CLI.

    python -m app.cli seed
    python -m app.cli grant-admin <telegram_id> [role]
    python -m app.cli generate-media
"""

from __future__ import annotations

import asyncio
import sys

from sqlalchemy import select

from app.db import get_session_factory
from app.models import AdminRole, User


async def _seed() -> None:
    from app.seed.seed import seed_all

    factory = get_session_factory()
    async with factory() as session:
        counts = await seed_all(session)
        print("seeded:", counts)


async def _grant_admin(telegram_id: int, role: str) -> None:
    factory = get_session_factory()
    async with factory() as session:
        res = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = res.scalar_one_or_none()
        if user is None:
            print("user not found; ask them to /start the bot first")
            sys.exit(1)
        user.admin_role = AdminRole(role)
        await session.commit()
        print(f"granted {role} to telegram_id={telegram_id}")


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "seed":
        asyncio.run(_seed())
    elif cmd == "grant-admin":
        asyncio.run(_grant_admin(int(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "super_admin"))
    elif cmd == "generate-media":
        from app.seed.generate_media import main as gen

        gen()
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
