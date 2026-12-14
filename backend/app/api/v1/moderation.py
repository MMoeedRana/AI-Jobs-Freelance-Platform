"""Reports from users, the staff moderation queue, and per-user dashboard overview counts."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api.deps import DB, Ctx, CurrentPrincipal
from app.api.v1.messaging import unread_messages_total
from app.core.config import get_settings
from app.core.errors import AppError, NotFound
from app.core.redis import enforce_rate_limit
from app.core.security import utcnow
from app.models import (
    Application,
    ApplicationStage,
    Job,
    JobStatus,
    Message,
    Notification,
    Organization,
    Project,
    ProjectStatus,
    Proposal,
    ProposalStatus,
    Report,
    ReportStatus,
    ReportTarget,
    SavedJob,
    User,
)
from app.schemas.marketplace import (
    Overview,
    ReportIn,
    ReportOut,
    ReportResolve,
    ReviewDecision,
    ReviewItem,
)
from app.services import marketplace as mk
from app.services.access import member_org_ids, require_staff
from app.services.audit import audit
from app.services.notify import notify

router = APIRouter(tags=["trust & safety"])

_MODELS = {
    ReportTarget.JOB: Job,
    ReportTarget.PROJECT: Project,
    ReportTarget.USER: User,
    ReportTarget.ORGANIZATION: Organization,
    ReportTarget.MESSAGE: Message,
}


@router.post(
    "/reports",
    response_model=ReportOut,
    status_code=201,
    summary="Report a listing, person or message",
)
async def create_report(data: ReportIn, principal: CurrentPrincipal, db: DB, ctx: Ctx) -> ReportOut:
    limit, window = get_settings().rate_limit_write
    await enforce_rate_limit("report", str(principal.user.id), max(5, limit // 6), window)
    target_type = ReportTarget(data.target_type)
    if await db.get(_MODELS[target_type], data.target_id) is None:
        raise NotFound("Nothing to report at that link.")
    if target_type == ReportTarget.USER and data.target_id == principal.user.id:
        raise AppError("You can't report yourself.", code="invalid_report")
    report = Report(
        reporter_id=principal.user.id,
        target_type=target_type,
        target_id=data.target_id,
        reason=data.reason,
        details=data.details,
    )
    db.add(report)
    await db.flush()
    audit(
        db,
        "report.created",
        actor_id=principal.user.id,
        target_type=data.target_type,
        target_id=str(data.target_id),
        ip=ctx.ip,
        reason=data.reason,
    )
    await db.commit()
    await db.refresh(report)
    return ReportOut.model_validate(report)


# ── Staff ──────────────────────────────────────────────────────────────────────


async def _label(db, r: Report) -> str | None:
    obj = await db.get(_MODELS[r.target_type], r.target_id)
    if obj is None:
        return None
    for attr in ("title", "name", "full_name"):
        if hasattr(obj, attr):
            return getattr(obj, attr)
    return (getattr(obj, "body", "") or "")[:120]


@router.get("/admin/reports", response_model=list[ReportOut], summary="Moderation: reports")
async def admin_reports(
    principal: CurrentPrincipal, db: DB, status: str = Query(default="open")
) -> list[ReportOut]:
    require_staff(principal.user)
    stmt = select(Report)
    if status in ReportStatus._value2member_map_:
        stmt = stmt.where(Report.status == ReportStatus(status))
    rows = (await db.scalars(stmt.order_by(Report.created_at.desc()).limit(200))).all()
    return [
        ReportOut.model_validate(r).model_copy(update={"target_label": await _label(db, r)})
        for r in rows
    ]


@router.post(
    "/admin/reports/{report_id}/resolve",
    response_model=ReportOut,
    summary="Moderation: resolve a report",
)
async def resolve_report(
    report_id: uuid.UUID, data: ReportResolve, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> ReportOut:
    require_staff(principal.user)
    report = await db.get(Report, report_id)
    if report is None:
        raise NotFound("Report not found.")
    if report.status != ReportStatus.OPEN:
        raise AppError("This report is already resolved.", code="already_resolved")
    report.status = ReportStatus(data.status)
    report.resolution = data.resolution
    report.resolved_by_id = principal.user.id
    report.resolved_at = utcnow()
    if data.unpublish and data.status == "actioned":
        target = await db.get(_MODELS[report.target_type], report.target_id)
        if isinstance(target, Job) and target.status in {
            JobStatus.PUBLISHED,
            JobStatus.PAUSED,
            JobStatus.PENDING_REVIEW,
        }:
            previous = target.status
            target.status = JobStatus.REJECTED
            target.moderation_note = data.resolution
            audit(
                db,
                "job.status_changed",
                actor_id=principal.user.id,
                organization_id=target.organization_id,
                target_type="job",
                target_id=str(target.id),
                ip=ctx.ip,
                previous=previous.value,
                new="rejected",
                reason="report_actioned",
            )
        elif isinstance(target, Project) and target.status in {
            ProjectStatus.OPEN,
            ProjectStatus.PENDING_REVIEW,
        }:
            previous = target.status
            target.status = ProjectStatus.REJECTED
            target.moderation_note = data.resolution
            audit(
                db,
                "project.status_changed",
                actor_id=principal.user.id,
                organization_id=target.organization_id,
                target_type="project",
                target_id=str(target.id),
                ip=ctx.ip,
                previous=previous.value,
                new="rejected",
                reason="report_actioned",
            )
    audit(
        db,
        "report.resolved",
        actor_id=principal.user.id,
        target_type="report",
        target_id=str(report.id),
        ip=ctx.ip,
        status=data.status,
        unpublish=data.unpublish,
    )
    await db.commit()
    await db.refresh(report)
    return ReportOut.model_validate(report).model_copy(
        update={"target_label": await _label(db, report)}
    )


@router.get(
    "/admin/review-queue",
    response_model=list[ReviewItem],
    summary="Moderation: listings awaiting review",
)
async def review_queue(principal: CurrentPrincipal, db: DB) -> list[ReviewItem]:
    require_staff(principal.user)
    jobs = (
        await db.scalars(
            select(Job).where(Job.status == JobStatus.PENDING_REVIEW).order_by(Job.updated_at)
        )
    ).all()
    projects = (
        await db.scalars(
            select(Project)
            .where(Project.status == ProjectStatus.PENDING_REVIEW)
            .order_by(Project.updated_at)
        )
    ).all()
    orgs = await mk.orgs_by_id(db, {x.organization_id for x in [*jobs, *projects]})
    items = [
        ReviewItem(
            kind="job",
            id=j.id,
            title=j.title,
            organization=mk.org_public(orgs[j.organization_id]),
            quality_flags=j.quality_flags,
            created_at=j.updated_at,
            description=j.description,
        )
        for j in jobs
    ] + [
        ReviewItem(
            kind="project",
            id=p.id,
            title=p.title,
            organization=mk.org_public(orgs[p.organization_id]),
            quality_flags=p.quality_flags,
            created_at=p.updated_at,
            description=p.description,
        )
        for p in projects
    ]
    return sorted(items, key=lambda i: i.created_at)


@router.post("/admin/{kind}/{item_id}/review", summary="Moderation: approve or reject a listing")
async def review_listing(
    kind: str,
    item_id: uuid.UUID,
    data: ReviewDecision,
    principal: CurrentPrincipal,
    db: DB,
    ctx: Ctx,
) -> dict:
    require_staff(principal.user)
    if kind not in {"jobs", "projects"}:
        raise NotFound("Not found.")
    model = Job if kind == "jobs" else Project
    item = await db.get(model, item_id)
    pending = JobStatus.PENDING_REVIEW if model is Job else ProjectStatus.PENDING_REVIEW
    if item is None or item.status != pending:
        raise NotFound("Nothing awaiting review here.")
    approved = data.decision == "approve"
    if model is Job:
        item.status = JobStatus.PUBLISHED if approved else JobStatus.REJECTED
    else:
        item.status = ProjectStatus.OPEN if approved else ProjectStatus.REJECTED
    if approved:
        item.published_at = item.published_at or utcnow()
    item.moderation_note = data.note
    singular = kind[:-1]
    notify(
        db,
        [item.created_by_id],
        kind=f"{singular}.review_decision",
        title=f"{item.title} was {'approved' if approved else 'not approved'}",
        body=data.note,
        link=f"/app/{'hiring' if model is Job else 'client'}/{item.id}",
    )
    audit(
        db,
        f"{singular}.status_changed",
        actor_id=principal.user.id,
        organization_id=item.organization_id,
        target_type=singular,
        target_id=str(item.id),
        ip=ctx.ip,
        previous="pending_review",
        new=item.status.value,
        reason=data.note or data.decision,
    )
    await db.commit()
    return {"id": str(item.id), "status": item.status.value}


# ── Overview ───────────────────────────────────────────────────────────────────


@router.get("/me/overview", response_model=Overview, summary="Real counts for my dashboard")
async def overview(principal: CurrentPrincipal, db: DB) -> Overview:
    user = principal.user
    apps = dict(
        (
            await db.execute(
                select(Application.stage, func.count())
                .where(Application.applicant_id == user.id)
                .group_by(Application.stage)
            )
        ).all()
    )
    props = dict(
        (
            await db.execute(
                select(Proposal.status, func.count())
                .where(Proposal.freelancer_id == user.id)
                .group_by(Proposal.status)
            )
        ).all()
    )
    out = Overview(
        applications={k.value: v for k, v in apps.items()},
        proposals={k.value: v for k, v in props.items()},
        saved_jobs=await db.scalar(
            select(func.count()).select_from(SavedJob).where(SavedJob.user_id == user.id)
        )
        or 0,
        unread_messages=await unread_messages_total(db, user.id),
        unread_notifications=await db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        )
        or 0,
        profile_completeness=await mk.profile_completeness(db, user.id),
    )
    orgs = await member_org_ids(db, user.id)
    if orgs:
        out.open_jobs = (
            await db.scalar(
                select(func.count())
                .select_from(Job)
                .where(Job.organization_id.in_(orgs), Job.status == JobStatus.PUBLISHED)
            )
            or 0
        )
        out.open_projects = (
            await db.scalar(
                select(func.count())
                .select_from(Project)
                .where(Project.organization_id.in_(orgs), Project.status == ProjectStatus.OPEN)
            )
            or 0
        )
        out.new_applicants = (
            await db.scalar(
                select(func.count())
                .select_from(Application)
                .where(
                    Application.organization_id.in_(orgs),
                    Application.stage == ApplicationStage.APPLIED,
                )
            )
            or 0
        )
        out.pending_proposals = (
            await db.scalar(
                select(func.count())
                .select_from(Proposal)
                .where(
                    Proposal.organization_id.in_(orgs), Proposal.status == ProposalStatus.SUBMITTED
                )
            )
            or 0
        )
    if user.platform_role.value in {"moderator", "admin"}:
        out.open_reports = (
            await db.scalar(
                select(func.count()).select_from(Report).where(Report.status == ReportStatus.OPEN)
            )
            or 0
        )
        out.review_queue = (
            await db.scalar(
                select(func.count()).select_from(Job).where(Job.status == JobStatus.PENDING_REVIEW)
            )
            or 0
        ) + (
            await db.scalar(
                select(func.count())
                .select_from(Project)
                .where(Project.status == ProjectStatus.PENDING_REVIEW)
            )
            or 0
        )
    return out
