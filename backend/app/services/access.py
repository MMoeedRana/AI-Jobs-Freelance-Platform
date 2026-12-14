"""Object-level authorization helpers. Every org-scoped read/write goes through these.

Rule of thumb: when a caller is not a member of the owning organisation we answer 404, not
403, so the API never confirms that another tenant's private object exists.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound, PermissionDenied
from app.models import OrganizationMember, OrgRole, PlatformRole, User

ALL_ROLES = frozenset(OrgRole)
ADMIN_ROLES = frozenset({OrgRole.OWNER, OrgRole.ADMIN})
HIRING_ROLES = frozenset({OrgRole.OWNER, OrgRole.ADMIN, OrgRole.RECRUITER})
CLIENT_ROLES = frozenset({OrgRole.OWNER, OrgRole.ADMIN, OrgRole.CLIENT_MANAGER})
STAFF_ROLES = frozenset({PlatformRole.MODERATOR, PlatformRole.ADMIN})


async def membership(
    db: AsyncSession, user_id: uuid.UUID, organization_id: uuid.UUID
) -> OrganizationMember | None:
    return await db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.user_id == user_id,
        )
    )


async def require_member(
    db: AsyncSession,
    user: User,
    organization_id: uuid.UUID,
    roles: Iterable[OrgRole] | None = ALL_ROLES,
    *,
    resource: str = "Workspace",
) -> OrganizationMember:
    member = await membership(db, user.id, organization_id)
    if member is None:
        raise NotFound(f"{resource} not found.")
    if roles is not None and member.role not in set(roles):
        raise PermissionDenied("Your workspace role does not allow this action.")
    return member


async def member_org_ids(db: AsyncSession, user_id: uuid.UUID) -> set[uuid.UUID]:
    rows = await db.scalars(
        select(OrganizationMember.organization_id).where(OrganizationMember.user_id == user_id)
    )
    return set(rows.all())


def require_staff(user: User) -> None:
    if user.platform_role not in STAFF_ROLES:
        raise NotFound("Not found.")
