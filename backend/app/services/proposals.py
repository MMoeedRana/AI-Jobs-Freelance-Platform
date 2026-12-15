"""Proposal writes shared by the HTTP API and the proposal assistant's approved write tool.

Both paths go through `submit_proposal`, so a proposal sent after an AI-assisted draft obeys the
same rules, notifications and audit record as one typed into the form.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Conflict, NotFound
from app.models import (
    OrganizationMember,
    OrgRole,
    Project,
    ProjectStatus,
    Proposal,
    ProposalStatus,
    User,
)
from app.services.access import membership
from app.services.audit import audit
from app.services.messaging import open_conversation
from app.services.notify import notify


async def client_contacts(db: AsyncSession, p: Project) -> list[uuid.UUID]:
    """Who hears about new proposals: the project's author, else workspace owners/admins."""
    if p.created_by_id and await membership(db, p.created_by_id, p.organization_id):
        return [p.created_by_id]
    rows = await db.scalars(
        select(OrganizationMember.user_id).where(
            OrganizationMember.organization_id == p.organization_id,
            OrganizationMember.role.in_([OrgRole.OWNER, OrgRole.ADMIN]),
        )
    )
    return list(rows.all())


async def submit_proposal(
    db: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    *,
    cover_letter: str,
    price: Decimal,
    timeline_days: int,
    ip: str | None = None,
    via: str = "web",
) -> Proposal:
    """Validate and stage a proposal (the caller commits)."""
    p = await db.get(Project, project_id)
    if p is None or p.status != ProjectStatus.OPEN:
        raise NotFound("Project not found.")
    if await membership(db, user.id, p.organization_id):
        raise AppError("You can't send a proposal to your own workspace.", code="own_project")
    existing = await db.scalar(
        select(Proposal).where(Proposal.project_id == p.id, Proposal.freelancer_id == user.id)
    )
    if existing and existing.status != ProposalStatus.WITHDRAWN:
        raise Conflict("You've already sent a proposal for this project.", code="already_proposed")
    if existing:
        # Re-sending after withdrawing reopens the same record and its conversation.
        existing.status = ProposalStatus.SUBMITTED
        existing.status_reason = None
        existing.cover_letter = cover_letter
        existing.price = price
        existing.timeline_days = timeline_days
        prop = existing
    else:
        prop = Proposal(
            project_id=p.id,
            organization_id=p.organization_id,
            freelancer_id=user.id,
            cover_letter=cover_letter,
            price=price,
            timeline_days=timeline_days,
        )
        db.add(prop)
        try:
            async with db.begin_nested():
                await db.flush()
        except IntegrityError as exc:
            raise Conflict(
                "You've already sent a proposal for this project.", code="already_proposed"
            ) from exc
        await open_conversation(
            db,
            organization_id=p.organization_id,
            subject=p.title,
            participants=[user.id, *await client_contacts(db, p)],
            proposal_id=prop.id,
        )
    notify(
        db,
        await client_contacts(db, p),
        kind="proposal.received",
        title=f"New proposal for {p.title}",
        body=user.full_name,
        link=f"/app/client/{p.id}",
    )
    audit(
        db,
        "proposal.created",
        actor_id=user.id,
        organization_id=p.organization_id,
        target_type="proposal",
        target_id=str(prop.id),
        ip=ip,
        project_id=str(p.id),
        via=via,
    )
    return prop
