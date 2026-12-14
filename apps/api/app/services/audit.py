from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog


def audit(
    db: AsyncSession,
    action: str,
    *,
    actor_id: uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    ip: str | None = None,
    request_id: str | None = None,
    **extra: object,
) -> None:
    """Stage an audit record in the current transaction (committed with the change)."""
    db.add(
        AuditLog(
            actor_user_id=actor_id,
            organization_id=organization_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            ip_address=ip,
            request_id=request_id,
            extra=dict(extra),
        )
    )
