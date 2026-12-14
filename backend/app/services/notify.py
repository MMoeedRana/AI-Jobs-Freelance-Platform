from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Notification


def notify(
    db: AsyncSession,
    user_ids: Iterable[uuid.UUID | None],
    *,
    kind: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    skip: uuid.UUID | None = None,
    **data: object,
) -> None:
    """Stage in-app notifications in the caller's transaction (deduplicated, actor skipped)."""
    seen: set[uuid.UUID] = set()
    for uid in user_ids:
        if uid is None or uid == skip or uid in seen:
            continue
        seen.add(uid)
        db.add(
            Notification(
                user_id=uid,
                kind=kind,
                title=title[:200],
                body=body,
                link=link,
                data={k: str(v) for k, v in data.items()},
            )
        )
