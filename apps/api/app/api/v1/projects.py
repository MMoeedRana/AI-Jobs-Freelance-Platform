"""Freelance projects (client side) and proposals (freelancer side)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Query
from sqlalchemy import Select, any_, delete, desc, func, or_, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import DB, Ctx, CurrentPrincipal, OptionalPrincipal
from app.core.config import get_settings
from app.core.errors import AppError, Conflict, NotFound
from app.core.redis import enforce_rate_limit
from app.core.security import utcnow
from app.models import (
    BudgetType,
    OrganizationMember,
    OrgRole,
    Project,
    ProjectSkill,
    ProjectStatus,
    Proposal,
    ProposalStatus,
    Skill,
    User,
)
from app.schemas.marketplace import (
    Page,
    ProjectBrief,
    ProjectIn,
    ProjectOut,
    ProjectUpdate,
    ProposalDecision,
    ProposalIn,
    ProposalOut,
    StatusChange,
)
from app.services import marketplace as mk
from app.services.access import ALL_ROLES, CLIENT_ROLES, member_org_ids, membership, require_member
from app.services.audit import audit
from app.services.messaging import conversation_id_for, open_conversation
from app.services.notify import notify
from app.services.pagination import next_offset_cursor, offset_from
from app.services.quality import check_listing, has_blocking
from app.services.skills import resolve_skills

router = APIRouter(tags=["projects"])

_EDITABLE = {
    ProjectStatus.DRAFT,
    ProjectStatus.PENDING_REVIEW,
    ProjectStatus.OPEN,
    ProjectStatus.REJECTED,
}
_MANUAL: dict[ProjectStatus, set[ProjectStatus]] = {
    ProjectStatus.OPEN: {ProjectStatus.CANCELLED},
    ProjectStatus.DRAFT: {ProjectStatus.CANCELLED},
    ProjectStatus.PENDING_REVIEW: {ProjectStatus.DRAFT},
    ProjectStatus.REJECTED: {ProjectStatus.DRAFT, ProjectStatus.CANCELLED},
    ProjectStatus.IN_PROGRESS: {ProjectStatus.COMPLETED, ProjectStatus.CANCELLED},
}
_PROPOSAL_FLOW: dict[ProposalStatus, set[ProposalStatus]] = {
    ProposalStatus.SUBMITTED: {
        ProposalStatus.SHORTLISTED,
        ProposalStatus.ACCEPTED,
        ProposalStatus.DECLINED,
    },
    ProposalStatus.SHORTLISTED: {ProposalStatus.ACCEPTED, ProposalStatus.DECLINED},
}
_OPEN_PROPOSALS = (ProposalStatus.SUBMITTED, ProposalStatus.SHORTLISTED)


def _quality(p: Project) -> list[dict]:
    return check_listing(
        title=p.title, description=p.description, pay_min=p.budget_min, pay_max=p.budget_max
    )


async def _set_skills(db, project: Project, names: list[str]) -> None:
    await db.execute(delete(ProjectSkill).where(ProjectSkill.project_id == project.id))
    for skill in await resolve_skills(db, names):
        db.add(ProjectSkill(project_id=project.id, skill_id=skill.id))


async def _serialize(
    db, projects: list[Project], viewer: User | None, member_orgs: set[uuid.UUID]
) -> list[ProjectOut]:
    if not projects:
        return []
    ids = [p.id for p in projects]
    orgs = await mk.orgs_by_id(db, {p.organization_id for p in projects})
    skills = await mk.project_skills(db, ids)
    counts = dict(
        (
            await db.execute(
                select(Proposal.project_id, func.count())
                .where(Proposal.project_id.in_(ids), Proposal.status != ProposalStatus.WITHDRAWN)
                .group_by(Proposal.project_id)
            )
        ).all()
    )
    mine: dict[uuid.UUID, tuple[uuid.UUID, str]] = {}
    have: set[str] = set()
    if viewer:
        for pid, project_id, status in (
            await db.execute(
                select(Proposal.id, Proposal.project_id, Proposal.status).where(
                    Proposal.freelancer_id == viewer.id, Proposal.project_id.in_(ids)
                )
            )
        ).all():
            mine[project_id] = (pid, status.value)
        have = await mk.user_skill_slugs(db, viewer.id)
    out = []
    for p in projects:
        manage = p.organization_id in member_orgs
        extra: dict = {"proposal_count": counts.get(p.id, 0)}
        if viewer and not manage:
            sk = skills.get(p.id, [])
            extra["match"] = mk.compute_match([(s.slug, s.name) for s in sk], [], have)
            if p.id in mine:
                extra["proposal_id"], extra["proposal_status"] = mine[p.id]
        out.append(
            mk.build_project_out(
                p, orgs[p.organization_id], skills.get(p.id, []), manage=manage, **extra
            )
        )
    return out


# ── Public ─────────────────────────────────────────────────────────────────────


@router.get("/projects", response_model=Page[ProjectOut], summary="Search open projects")
async def search_projects(
    db: DB,
    viewer: OptionalPrincipal,
    q: str | None = Query(default=None, max_length=200),
    budget_type: list[Literal["fixed", "hourly"]] = Query(default=[]),
    skills: list[str] = Query(default=[], max_length=10),
    min_budget: Decimal | None = Query(default=None, ge=0),
    sort: Literal["relevance", "newest", "budget"] = "relevance",
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
) -> Page[ProjectOut]:
    stmt: Select = select(Project).where(Project.status == ProjectStatus.OPEN)
    rank = None
    if q and q.strip():
        tsq = func.websearch_to_tsquery("english", q.strip())
        rank = func.ts_rank_cd(Project.search_vector, tsq)
        skill_hit = Project.id.in_(
            select(ProjectSkill.project_id)
            .join(Skill, Skill.id == ProjectSkill.skill_id)
            .where(
                or_(
                    func.lower(Skill.name) == q.strip().lower(),
                    any_(Skill.aliases) == q.strip().lower(),
                )
            )
        )
        stmt = stmt.where(or_(Project.search_vector.op("@@")(tsq), skill_hit))
    if budget_type:
        stmt = stmt.where(Project.budget_type.in_([BudgetType(b) for b in budget_type]))
    if skills:
        stmt = stmt.where(
            Project.id.in_(
                select(ProjectSkill.project_id)
                .join(Skill, Skill.id == ProjectSkill.skill_id)
                .where(Skill.slug.in_(skills))
            )
        )
    if min_budget is not None:
        stmt = stmt.where(func.coalesce(Project.budget_max, Project.budget_min) >= min_budget)
    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    if sort == "budget":
        stmt = stmt.order_by(
            desc(func.coalesce(Project.budget_max, Project.budget_min)).nulls_last(), Project.id
        )
    elif sort == "relevance" and rank is not None:
        stmt = stmt.order_by(desc(rank), Project.published_at.desc(), Project.id)
    else:
        stmt = stmt.order_by(Project.published_at.desc(), Project.id)
    offset = offset_from(cursor)
    rows = list((await db.scalars(stmt.offset(offset).limit(limit + 1))).all())
    user = viewer.user if viewer else None
    orgs = await member_org_ids(db, user.id) if user else set()
    items = await _serialize(db, rows[:limit], user, orgs)
    return Page(items=items, next_cursor=next_offset_cursor(offset, limit, len(rows)), total=total)


@router.get("/projects/{project_id}", response_model=ProjectOut, summary="Project detail")
async def project_detail(project_id: uuid.UUID, db: DB, viewer: OptionalPrincipal) -> ProjectOut:
    p = await db.get(Project, project_id)
    if p is None:
        raise NotFound("Project not found.")
    user = viewer.user if viewer else None
    orgs = await member_org_ids(db, user.id) if user else set()
    visible = p.status == ProjectStatus.OPEN or p.organization_id in orgs
    if not visible and user:
        visible = bool(
            await db.scalar(
                select(Proposal.id).where(
                    Proposal.project_id == p.id, Proposal.freelancer_id == user.id
                )
            )
        )
    if not visible:
        raise NotFound("Project not found.")
    return (await _serialize(db, [p], user, orgs))[0]


# ── Client management ──────────────────────────────────────────────────────────


async def _project_for(db, user: User, project_id: uuid.UUID, roles=CLIENT_ROLES) -> Project:
    p = await db.get(Project, project_id)
    if p is None:
        raise NotFound("Project not found.")
    await require_member(db, user, p.organization_id, roles, resource="Project")
    return p


@router.get(
    "/orgs/{org_id}/projects", response_model=list[ProjectOut], summary="Workspace projects"
)
async def org_projects(org_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> list[ProjectOut]:
    await require_member(db, principal.user, org_id, ALL_ROLES)
    rows = (
        await db.scalars(
            select(Project)
            .where(Project.organization_id == org_id)
            .order_by(Project.updated_at.desc())
            .limit(200)
        )
    ).all()
    return await _serialize(db, list(rows), principal.user, {org_id})


@router.post(
    "/orgs/{org_id}/projects",
    response_model=ProjectOut,
    status_code=201,
    summary="Create a project draft",
)
async def create_project(
    org_id: uuid.UUID, data: ProjectIn, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> ProjectOut:
    await require_member(db, principal.user, org_id, CLIENT_ROLES)
    p = Project(
        organization_id=org_id,
        created_by_id=principal.user.id,
        title=data.title,
        description=data.description,
        budget_type=BudgetType(data.budget_type),
        budget_min=data.budget_min,
        budget_max=data.budget_max,
        currency=data.currency,
        duration_weeks=data.duration_weeks,
        status=ProjectStatus.DRAFT,
    )
    p.quality_flags = _quality(p)
    db.add(p)
    await db.flush()
    await _set_skills(db, p, data.skills)
    audit(
        db,
        "project.created",
        actor_id=principal.user.id,
        organization_id=org_id,
        target_type="project",
        target_id=str(p.id),
        ip=ctx.ip,
    )
    await db.commit()
    await db.refresh(p)
    return (await _serialize(db, [p], principal.user, {org_id}))[0]


@router.patch("/projects/{project_id}", response_model=ProjectOut, summary="Edit a project")
async def update_project(
    project_id: uuid.UUID, data: ProjectUpdate, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> ProjectOut:
    p = await _project_for(db, principal.user, project_id)
    if p.status not in _EDITABLE:
        raise AppError("This project can no longer be edited.", code="project_locked")
    changes = data.model_dump(exclude_unset=True)
    skills = changes.pop("skills", None)
    for key, value in changes.items():
        if value is None and key in {"title", "description", "budget_type", "currency"}:
            continue
        setattr(p, key, BudgetType(value) if key == "budget_type" else value)
    if p.budget_min is not None and p.budget_max is not None and p.budget_min > p.budget_max:
        raise AppError(
            "Minimum budget must not exceed the maximum.", code="validation_error", status_code=422
        )
    if skills is not None:
        await _set_skills(db, p, skills)
    p.quality_flags = _quality(p)
    previous = p.status
    if p.status == ProjectStatus.OPEN and has_blocking(p.quality_flags):
        p.status = ProjectStatus.PENDING_REVIEW
    audit(
        db,
        "project.updated",
        actor_id=principal.user.id,
        organization_id=p.organization_id,
        target_type="project",
        target_id=str(p.id),
        ip=ctx.ip,
        fields=sorted(changes),
        previous_status=previous.value,
        new_status=p.status.value,
    )
    await db.commit()
    await db.refresh(p)
    return (await _serialize(db, [p], principal.user, {p.organization_id}))[0]


@router.post(
    "/projects/{project_id}/publish",
    response_model=ProjectOut,
    summary="Publish (or submit for review)",
)
async def publish_project(
    project_id: uuid.UUID, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> ProjectOut:
    p = await _project_for(db, principal.user, project_id)
    if p.status not in {ProjectStatus.DRAFT, ProjectStatus.REJECTED}:
        raise AppError(
            f"A {p.status.value.replace('_', ' ')} project can't be published.",
            code="invalid_transition",
        )
    if not await db.scalar(
        select(func.count()).select_from(ProjectSkill).where(ProjectSkill.project_id == p.id)
    ):
        raise AppError("Tag at least one skill before publishing.", code="skills_required")
    p.quality_flags = _quality(p)
    previous = p.status
    if has_blocking(p.quality_flags):
        p.status = ProjectStatus.PENDING_REVIEW
    else:
        p.status = ProjectStatus.OPEN
        p.published_at = p.published_at or utcnow()
        p.moderation_note = None
    audit(
        db,
        "project.status_changed",
        actor_id=principal.user.id,
        organization_id=p.organization_id,
        target_type="project",
        target_id=str(p.id),
        ip=ctx.ip,
        previous=previous.value,
        new=p.status.value,
        reason="publish",
    )
    await db.commit()
    await db.refresh(p)
    return (await _serialize(db, [p], principal.user, {p.organization_id}))[0]


@router.post(
    "/projects/{project_id}/status",
    response_model=ProjectOut,
    summary="Cancel, complete or withdraw a project",
)
async def change_project_status(
    project_id: uuid.UUID, data: StatusChange, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> ProjectOut:
    p = await _project_for(db, principal.user, project_id)
    try:
        target = ProjectStatus(data.status)
    except ValueError as exc:
        raise AppError("Unknown status.", code="invalid_transition") from exc
    if target not in _MANUAL.get(p.status, set()):
        raise AppError(
            f"Can't move a {p.status.value.replace('_', ' ')} project to {target.value.replace('_', ' ')}.",
            code="invalid_transition",
        )
    previous = p.status
    p.status = target
    if target == ProjectStatus.CANCELLED:
        open_props = (
            await db.scalars(
                select(Proposal).where(
                    Proposal.project_id == p.id, Proposal.status.in_(_OPEN_PROPOSALS)
                )
            )
        ).all()
        for prop in open_props:
            prop.status = ProposalStatus.DECLINED
            prop.status_reason = "The client cancelled this project."
        notify(
            db,
            [pr.freelancer_id for pr in open_props],
            kind="proposal.status_changed",
            title=f"{p.title} was cancelled",
            link="/app/proposals",
        )
    audit(
        db,
        "project.status_changed",
        actor_id=principal.user.id,
        organization_id=p.organization_id,
        target_type="project",
        target_id=str(p.id),
        ip=ctx.ip,
        previous=previous.value,
        new=target.value,
        reason=data.reason,
    )
    await db.commit()
    await db.refresh(p)
    return (await _serialize(db, [p], principal.user, {p.organization_id}))[0]


# ── Proposals ──────────────────────────────────────────────────────────────────


async def _client_contacts(db, p: Project) -> list[uuid.UUID]:
    if p.created_by_id and await membership(db, p.created_by_id, p.organization_id):
        return [p.created_by_id]
    rows = await db.scalars(
        select(OrganizationMember.user_id).where(
            OrganizationMember.organization_id == p.organization_id,
            OrganizationMember.role.in_([OrgRole.OWNER, OrgRole.ADMIN]),
        )
    )
    return list(rows.all())


async def _proposals_out(db, props: list[Proposal], *, org_view: bool) -> list[ProposalOut]:
    if not props:
        return []
    projects = {
        p.id: p
        for p in (
            await db.scalars(select(Project).where(Project.id.in_({x.project_id for x in props})))
        ).all()
    }
    orgs = await mk.orgs_by_id(db, {p.organization_id for p in projects.values()})
    summaries = (
        await mk.applicant_summaries(db, {x.freelancer_id for x in props}) if org_view else {}
    )
    skills = await mk.project_skills(db, list(projects)) if org_view else {}
    out = []
    for x in props:
        p = projects[x.project_id]
        item = ProposalOut(
            id=x.id,
            status=x.status.value,
            status_reason=x.status_reason,
            cover_letter=x.cover_letter,
            price=x.price,
            timeline_days=x.timeline_days,
            created_at=x.created_at,
            updated_at=x.updated_at,
            project=ProjectBrief(
                id=p.id,
                title=p.title,
                status=p.status.value,
                budget_type=p.budget_type.value,
                currency=p.currency,
                organization=mk.org_public(orgs[p.organization_id]),
            ),
            conversation_id=await conversation_id_for(db, proposal_id=x.id),
        )
        if org_view:
            item.freelancer = summaries.get(x.freelancer_id)
            have = await mk.user_skill_slugs(db, x.freelancer_id)
            item.match = mk.compute_match(
                [(s.slug, s.name) for s in skills.get(p.id, [])], [], have
            )
        out.append(item)
    return out


@router.post(
    "/projects/{project_id}/proposals",
    response_model=ProposalOut,
    status_code=201,
    summary="Submit a proposal",
)
async def submit_proposal(
    project_id: uuid.UUID, data: ProposalIn, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> ProposalOut:
    user = principal.user
    limit, window = get_settings().rate_limit_write
    await enforce_rate_limit("write", str(user.id), limit, window)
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
        existing.status = ProposalStatus.SUBMITTED
        existing.status_reason = None
        existing.cover_letter = data.cover_letter
        existing.price = data.price
        existing.timeline_days = data.timeline_days
        prop = existing
    else:
        prop = Proposal(
            project_id=p.id,
            organization_id=p.organization_id,
            freelancer_id=user.id,
            cover_letter=data.cover_letter,
            price=data.price,
            timeline_days=data.timeline_days,
        )
        db.add(prop)
        try:
            await db.flush()
        except IntegrityError as exc:
            await db.rollback()
            raise Conflict(
                "You've already sent a proposal for this project.", code="already_proposed"
            ) from exc
        await open_conversation(
            db,
            organization_id=p.organization_id,
            subject=p.title,
            participants=[user.id, *await _client_contacts(db, p)],
            proposal_id=prop.id,
        )
    notify(
        db,
        await _client_contacts(db, p),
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
        ip=ctx.ip,
        project_id=str(p.id),
    )
    await db.commit()
    await db.refresh(prop)
    return (await _proposals_out(db, [prop], org_view=False))[0]


@router.get("/me/proposals", response_model=list[ProposalOut], summary="My proposals")
async def my_proposals(principal: CurrentPrincipal, db: DB) -> list[ProposalOut]:
    rows = (
        await db.scalars(
            select(Proposal)
            .where(Proposal.freelancer_id == principal.user.id)
            .order_by(Proposal.updated_at.desc())
            .limit(200)
        )
    ).all()
    return await _proposals_out(db, list(rows), org_view=False)


@router.post(
    "/proposals/{proposal_id}/withdraw", response_model=ProposalOut, summary="Withdraw my proposal"
)
async def withdraw_proposal(
    proposal_id: uuid.UUID, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> ProposalOut:
    prop = await db.get(Proposal, proposal_id)
    if prop is None or prop.freelancer_id != principal.user.id:
        raise NotFound("Proposal not found.")
    if prop.status not in _OPEN_PROPOSALS:
        raise AppError("Only open proposals can be withdrawn.", code="invalid_transition")
    previous = prop.status
    prop.status = ProposalStatus.WITHDRAWN
    audit(
        db,
        "proposal.status_changed",
        actor_id=principal.user.id,
        organization_id=prop.organization_id,
        target_type="proposal",
        target_id=str(prop.id),
        ip=ctx.ip,
        previous=previous.value,
        new="withdrawn",
    )
    await db.commit()
    await db.refresh(prop)
    return (await _proposals_out(db, [prop], org_view=False))[0]


@router.get(
    "/projects/{project_id}/proposals",
    response_model=list[ProposalOut],
    summary="Proposals for a project",
)
async def project_proposals(
    project_id: uuid.UUID,
    principal: CurrentPrincipal,
    db: DB,
    sort: Literal["newest", "match", "price"] = "newest",
) -> list[ProposalOut]:
    p = await _project_for(db, principal.user, project_id, ALL_ROLES)
    rows = (
        await db.scalars(
            select(Proposal)
            .where(Proposal.project_id == p.id, Proposal.status != ProposalStatus.WITHDRAWN)
            .order_by(Proposal.created_at.desc())
        )
    ).all()
    items = await _proposals_out(db, list(rows), org_view=True)
    if sort == "match":
        items.sort(key=lambda x: x.match.score if x.match else 0, reverse=True)
    elif sort == "price":
        items.sort(key=lambda x: x.price)
    return items


@router.get("/proposals/{proposal_id}", response_model=ProposalOut, summary="Proposal detail")
async def proposal_detail(
    proposal_id: uuid.UUID, principal: CurrentPrincipal, db: DB
) -> ProposalOut:
    prop = await db.get(Proposal, proposal_id)
    if prop is None:
        raise NotFound("Proposal not found.")
    if prop.freelancer_id == principal.user.id:
        return (await _proposals_out(db, [prop], org_view=False))[0]
    await require_member(db, principal.user, prop.organization_id, ALL_ROLES, resource="Proposal")
    return (await _proposals_out(db, [prop], org_view=True))[0]


@router.post(
    "/proposals/{proposal_id}/decision",
    response_model=ProposalOut,
    summary="Shortlist, accept or decline",
)
async def decide_proposal(
    proposal_id: uuid.UUID, data: ProposalDecision, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> ProposalOut:
    prop = await db.get(Proposal, proposal_id)
    if prop is None:
        raise NotFound("Proposal not found.")
    await require_member(
        db, principal.user, prop.organization_id, CLIENT_ROLES, resource="Proposal"
    )
    target = ProposalStatus(data.status)
    if target not in _PROPOSAL_FLOW.get(prop.status, set()):
        raise AppError(
            f"Can't move a {prop.status.value} proposal to {target.value}.",
            code="invalid_transition",
        )
    project = await db.get(Project, prop.project_id)
    if target == ProposalStatus.ACCEPTED and project.status != ProjectStatus.OPEN:
        raise AppError("This project is no longer open.", code="project_not_open")
    previous = prop.status
    prop.status = target
    prop.status_reason = data.reason
    titles = {
        ProposalStatus.SHORTLISTED: f"You're shortlisted for {project.title}",
        ProposalStatus.ACCEPTED: f"Your proposal for {project.title} was accepted",
        ProposalStatus.DECLINED: f"Update on {project.title}",
    }
    notify(
        db,
        [prop.freelancer_id],
        kind="proposal.status_changed",
        title=titles[target],
        link=f"/app/proposals/{prop.id}",
    )
    if target == ProposalStatus.ACCEPTED:
        project.status = ProjectStatus.IN_PROGRESS
        others = (
            await db.scalars(
                select(Proposal).where(
                    Proposal.project_id == project.id,
                    Proposal.id != prop.id,
                    Proposal.status.in_(_OPEN_PROPOSALS),
                )
            )
        ).all()
        for other in others:
            other.status = ProposalStatus.DECLINED
            other.status_reason = "The client hired another freelancer."
        notify(
            db,
            [o.freelancer_id for o in others],
            kind="proposal.status_changed",
            title=f"Update on {project.title}",
            link="/app/proposals",
        )
        audit(
            db,
            "project.status_changed",
            actor_id=principal.user.id,
            organization_id=project.organization_id,
            target_type="project",
            target_id=str(project.id),
            ip=ctx.ip,
            previous="open",
            new="in_progress",
            reason="proposal_accepted",
        )
    audit(
        db,
        "proposal.status_changed",
        actor_id=principal.user.id,
        organization_id=prop.organization_id,
        target_type="proposal",
        target_id=str(prop.id),
        ip=ctx.ip,
        previous=previous.value,
        new=target.value,
        reason=data.reason,
    )
    await db.commit()
    await db.refresh(prop)
    return (await _proposals_out(db, [prop], org_view=True))[0]
