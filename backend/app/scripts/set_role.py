"""Grant a platform role (support / moderator / admin) to an existing account.

python -m app.scripts.set_role someone@example.com moderator
"""

from __future__ import annotations

import argparse
import asyncio

from sqlalchemy import func, select

from app.db.session import dispose_engine, get_sessionmaker
from app.models import AuditLog, PlatformRole, User


async def main(email: str, role: str) -> None:
    async with get_sessionmaker()() as db:
        user = await db.scalar(select(User).where(func.lower(User.email) == email.lower()))
        if user is None:
            raise SystemExit("No account with that email.")
        previous = user.platform_role
        user.platform_role = PlatformRole(role)
        db.add(
            AuditLog(
                actor_user_id=None,
                action="user.platform_role_changed",
                target_type="user",
                target_id=str(user.id),
                extra={"previous": previous.value, "new": role, "via": "cli"},
            )
        )
        await db.commit()
        print(f"{user.email}: {previous.value} → {role}")
    await dispose_engine()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("role", choices=[r.value for r in PlatformRole])
    args = parser.parse_args()
    asyncio.run(main(args.email, args.role))
