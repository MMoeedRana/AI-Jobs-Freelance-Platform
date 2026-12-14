"""Workspaces: settings and team membership (owner/admin managed)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Response
from sqlalchemy import func, select

from app.api.deps import DB, Ctx, CurrentPrincipal
from app.core.errors import AppError, Conflict, NotFound, PermissionDenied
from app.models import Organization, OrganizationKind, OrganizationMember, OrgRole, User
from app.schemas.marketplace import MemberAdd, MemberOut, MemberUpdate, OrgCreate, OrgOut, OrgUpdate
from app.services.access import ADMIN_ROLES, require_member
from app.services.audit import audit
from app.services.auth_service import slugify_org
from app.services.notify import notify

router = APIRouter(prefix="/orgs", tags=["organizations"])


def _org_out(org: Organization, role: OrgRole | None) -> OrgOut:
    out = OrgOut.model_validate(org, from_attributes=True)
    return out.model_copy(update={"role": role.value if role else None})


@router.get("", response_model=list[OrgOut], summary="Workspaces I belong to")
async def my_orgs(principal: CurrentPrincipal, db: DB) -> list[OrgOut]:
    rows = await db.execute(
        select(Organization, OrganizationMember.role)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(OrganizationMember.user_id == principal.user.id)
        .order_by(Organization.created_at)
    )
    return [_org_out(o, r) for o, r in rows.all()]


@router.post("", response_model=OrgOut, status_code=201, summary="Create a workspace")
async def create_org(data: OrgCreate, principal: CurrentPrincipal, db: DB, ctx: Ctx) -> OrgOut:
    count = await db.scalar(
        select(func.count())
        .select_from(OrganizationMember)
        .where(
            OrganizationMember.user_id == principal.user.id,
            OrganizationMember.role == OrgRole.OWNER,
        )
    )
    if (count or 0) >= 5:
        raise AppError("You can own up to 5 workspaces.", code="org_limit")
    org = Organization(
        name=data.name.strip(),
        slug=slugify_org(data.name),
        kind=OrganizationKind(data.kind),
        created_by_id=principal.user.id,
    )
    db.add(org)
    await db.flush()
    db.add(
        OrganizationMember(organization_id=org.id, user_id=principal.user.id, role=OrgRole.OWNER)
    )
    audit(db, "org.created", actor_id=principal.user.id, organization_id=org.id, ip=ctx.ip)
    await db.commit()
    return _org_out(org, OrgRole.OWNER)


@router.get("/{org_id}", response_model=OrgOut)
async def get_org(org_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> OrgOut:
    member = await require_member(db, principal.user, org_id)
    return _org_out(await db.get(Organization, org_id), member.role)


@router.patch("/{org_id}", response_model=OrgOut)
async def update_org(
    org_id: uuid.UUID, data: OrgUpdate, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> OrgOut:
    member = await require_member(db, principal.user, org_id, ADMIN_ROLES)
    org = await db.get(Organization, org_id)
    changes = data.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(org, key, OrganizationKind(value) if key == "kind" else value)
    audit(
        db,
        "org.updated",
        actor_id=principal.user.id,
        organization_id=org_id,
        ip=ctx.ip,
        fields=sorted(changes),
    )
    await db.commit()
    return _org_out(org, member.role)


@router.get("/{org_id}/members", response_model=list[MemberOut])
async def list_members(org_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> list[MemberOut]:
    await require_member(db, principal.user, org_id)
    rows = await db.execute(
        select(OrganizationMember, User)
        .join(User, User.id == OrganizationMember.user_id)
        .where(OrganizationMember.organization_id == org_id)
        .order_by(OrganizationMember.created_at)
    )
    return [
        MemberOut(
            id=m.id,
            user_id=u.id,
            full_name=u.full_name,
            email=u.email,
            role=m.role.value,
            joined_at=m.created_at,
        )
        for m, u in rows.all()
    ]


@router.post("/{org_id}/members", response_model=MemberOut, status_code=201)
async def add_member(
    org_id: uuid.UUID, data: MemberAdd, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> MemberOut:
    actor = await require_member(db, principal.user, org_id, ADMIN_ROLES)
    if data.role == "owner" and actor.role != OrgRole.OWNER:
        raise PermissionDenied("Only owners can add another owner.")
    user = await db.scalar(select(User).where(func.lower(User.email) == data.email.strip().lower()))
    # Phase 2 adds existing accounts only; email invitations arrive with the notifications service.
    if user is None or not user.is_active:
        raise NotFound(
            "No active account uses that email. Ask them to sign up first.", code="user_not_found"
        )
    existing = await db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == org_id, OrganizationMember.user_id == user.id
        )
    )
    if existing:
        raise Conflict("That person is already in this workspace.", code="already_member")
    member = OrganizationMember(organization_id=org_id, user_id=user.id, role=OrgRole(data.role))
    db.add(member)
    org = await db.get(Organization, org_id)
    notify(
        db,
        [user.id],
        kind="org.member_added",
        title=f"You were added to {org.name}",
        body=f"Role: {data.role.replace('_', ' ')}",
        link="/app/workspace",
    )
    audit(
        db,
        "org.member_added",
        actor_id=principal.user.id,
        organization_id=org_id,
        target_type="user",
        target_id=str(user.id),
        ip=ctx.ip,
        role=data.role,
    )
    await db.commit()
    return MemberOut(
        id=member.id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=member.role.value,
        joined_at=member.created_at,
    )


async def _owner_count(db, org_id: uuid.UUID) -> int:
    return (
        await db.scalar(
            select(func.count())
            .select_from(OrganizationMember)
            .where(
                OrganizationMember.organization_id == org_id,
                OrganizationMember.role == OrgRole.OWNER,
            )
        )
        or 0
    )


async def _target(db, org_id: uuid.UUID, member_id: uuid.UUID) -> OrganizationMember:
    member = await db.get(OrganizationMember, member_id)
    if member is None or member.organization_id != org_id:
        raise NotFound("Member not found.")
    return member


@router.patch("/{org_id}/members/{member_id}", response_model=MemberOut)
async def update_member(
    org_id: uuid.UUID,
    member_id: uuid.UUID,
    data: MemberUpdate,
    principal: CurrentPrincipal,
    db: DB,
    ctx: Ctx,
) -> MemberOut:
    actor = await require_member(db, principal.user, org_id, ADMIN_ROLES)
    member = await _target(db, org_id, member_id)
    new_role = OrgRole(data.role)
    if OrgRole.OWNER in (member.role, new_role) and actor.role != OrgRole.OWNER:
        raise PermissionDenied("Only owners can change ownership.")
    if (
        member.role == OrgRole.OWNER
        and new_role != OrgRole.OWNER
        and await _owner_count(db, org_id) <= 1
    ):
        raise AppError("A workspace needs at least one owner.", code="last_owner")
    previous = member.role
    member.role = new_role
    audit(
        db,
        "org.member_role_changed",
        actor_id=principal.user.id,
        organization_id=org_id,
        target_type="user",
        target_id=str(member.user_id),
        ip=ctx.ip,
        previous=previous.value,
        new=new_role.value,
    )
    await db.commit()
    user = await db.get(User, member.user_id)
    return MemberOut(
        id=member.id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=member.role.value,
        joined_at=member.created_at,
    )


@router.delete("/{org_id}/members/{member_id}", status_code=204)
async def remove_member(
    org_id: uuid.UUID, member_id: uuid.UUID, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> Response:
    member = await _target(db, org_id, member_id)
    leaving_self = member.user_id == principal.user.id
    actor = await require_member(db, principal.user, org_id, None if leaving_self else ADMIN_ROLES)
    if member.role == OrgRole.OWNER:
        if not leaving_self and actor.role != OrgRole.OWNER:
            raise PermissionDenied("Only owners can remove an owner.")
        if await _owner_count(db, org_id) <= 1:
            raise AppError("A workspace needs at least one owner.", code="last_owner")
    await db.delete(member)
    audit(
        db,
        "org.member_removed",
        actor_id=principal.user.id,
        organization_id=org_id,
        target_type="user",
        target_id=str(member.user_id),
        ip=ctx.ip,
    )
    await db.commit()
    return Response(status_code=204)
