"""Application writes shared by the HTTP API and the agents' approved write tools.

Both paths go through these functions, so an AI-assisted action obeys exactly the same rules,
permission checks, notifications and audit records as a click in the UI.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Conflict, NotFound
from app.core.security import utcnow
from app.models import (
    TERMINAL_STAGES,
    Application,
    ApplicationStage,
    ApplicationStageEvent,
    Document,
    DocumentStatus,
    Job,
    JobStatus,
    OrganizationMember,
    OrgRole,
    RecommendationEvent,
    User,
)
from app.services.access import HIRING_ROLES, membership, require_member
from app.services.audit import audit
from app.services.messaging import open_conversation
from app.services.notify import notify

ORG_STAGES = ["in_review", "shortlisted", "interview", "offer", "hired", "rejected"]
STAGE_LABEL = {
    "applied": "Applied",
    "in_review": "In review",
    "shortlisted": "Shortlisted",
    "interview": "Interview",
    "offer": "Offer",
    "hired": "Hired",
    "rejected": "Not selected",
    "withdrawn": "Withdrawn",
}


def allowed_stages(stage: ApplicationStage) -> list[str]:
    if stage == ApplicationStage.REJECTED:
        return ["in_review"]
    if stage in TERMINAL_STAGES:
        return []
    return [s for s in ORG_STAGES if s != stage.value]


async def hiring_contacts(db: AsyncSession, job: Job) -> list[uuid.UUID]:
    """Who hears about new applicants: the job's author, else workspace owners/admins."""
    if job.created_by_id and await membership(db, job.created_by_id, job.organization_id):
        return [job.created_by_id]
    rows = await db.scalars(
        select(OrganizationMember.user_id).where(
            OrganizationMember.organization_id == job.organization_id,
            OrganizationMember.role.in_([OrgRole.OWNER, OrgRole.ADMIN]),
        )
    )
    return list(rows.all())


async def submit_application(
    db: AsyncSession,
    user: User,
    job_id: uuid.UUID,
    *,
    cover_letter: str | None,
    resume_document_id: uuid.UUID | None,
    ip: str | None = None,
    via: str = "web",
) -> Application:
    """Validate and stage a new application (the caller commits)."""
    job = await db.get(Job, job_id)
    if job is None or job.status != JobStatus.PUBLISHED:
        raise NotFound("Job not found.")
    if job.closes_at and job.closes_at <= utcnow():
        raise AppError("Applications for this job have closed.", code="job_closed")
    if await membership(db, user.id, job.organization_id):
        raise AppError("You can't apply to a job in your own workspace.", code="own_job")
    resume = None
    if resume_document_id:
        resume = await db.get(Document, resume_document_id)
        if resume is None or resume.owner_user_id != user.id:
            raise NotFound("CV not found.")
        if resume.status != DocumentStatus.READY:
            raise AppError(
                "That CV is still processing or couldn't be read. Choose another one.",
                code="resume_not_ready",
            )
    existing = await db.scalar(
        select(Application).where(Application.job_id == job.id, Application.applicant_id == user.id)
    )
    if existing:
        if existing.stage != ApplicationStage.WITHDRAWN:
            raise Conflict("You've already applied to this job.", code="already_applied")
        # Re-applying after withdrawing reopens the same record (keeps history intact).
        existing.stage = ApplicationStage.APPLIED
        existing.cover_letter = cover_letter
        existing.resume_document_id = resume.id if resume else None
        existing.resume_label = resume.label if resume else None
        existing.stage_changed_at = utcnow()
        app = existing
        db.add(
            ApplicationStageEvent(
                application_id=app.id, actor_id=user.id, from_stage="withdrawn", to_stage="applied"
            )
        )
    else:
        app = Application(
            job_id=job.id,
            organization_id=job.organization_id,
            applicant_id=user.id,
            cover_letter=cover_letter,
            resume_document_id=resume.id if resume else None,
            resume_label=resume.label if resume else None,
        )
        db.add(app)
        try:
            async with db.begin_nested():
                await db.flush()
        except IntegrityError as exc:
            raise Conflict("You've already applied to this job.", code="already_applied") from exc
        db.add(
            ApplicationStageEvent(
                application_id=app.id, actor_id=user.id, from_stage=None, to_stage="applied"
            )
        )
        contacts = await hiring_contacts(db, job)
        await open_conversation(
            db,
            organization_id=job.organization_id,
            subject=job.title,
            participants=[user.id, *contacts],
            application_id=app.id,
        )
    notify(
        db,
        await hiring_contacts(db, job),
        kind="application.received",
        title=f"New applicant for {job.title}",
        body=user.full_name,
        link=f"/app/hiring/{job.id}",
        application_id=app.id,
    )
    audit(
        db,
        "application.created",
        actor_id=user.id,
        organization_id=job.organization_id,
        target_type="application",
        target_id=str(app.id),
        ip=ip,
        job_id=str(job.id),
        via=via,
    )
    # Implicit feedback for the job-fit model (no score: it may not have been recommended).
    db.add(RecommendationEvent(user_id=user.id, item_kind="job", item_id=job.id, action="apply"))
    return app


async def change_stage(
    db: AsyncSession,
    actor: User,
    app_id: uuid.UUID,
    stage: str,
    *,
    reason: str | None = None,
    ip: str | None = None,
    via: str = "web",
    job_id: uuid.UUID | None = None,
) -> Application:
    """Move an applicant through the pipeline (hiring roles only; the caller commits).

    ``job_id`` pins the application to a job: used by agents so a proposal made while reviewing
    one job can never move an applicant of another.
    """
    app = await db.get(Application, app_id)
    if app is None or (job_id is not None and app.job_id != job_id):
        raise NotFound("Application not found.")
    await require_member(db, actor, app.organization_id, HIRING_ROLES, resource="Application")
    if stage not in allowed_stages(app.stage):
        raise AppError(
            f"Can't move from {STAGE_LABEL[app.stage.value]} to {STAGE_LABEL.get(stage, stage)}.",
            code="invalid_transition",
        )
    previous = app.stage
    app.stage = ApplicationStage(stage)
    app.stage_changed_at = utcnow()
    db.add(
        ApplicationStageEvent(
            application_id=app.id,
            actor_id=actor.id,
            from_stage=previous.value,
            to_stage=stage,
            reason=reason,
        )
    )
    job = await db.get(Job, app.job_id)
    notify(
        db,
        [app.applicant_id],
        kind="application.stage_changed",
        title=f"{job.title}: {STAGE_LABEL[stage]}",
        body="Your application status was updated.",
        link=f"/app/applications/{app.id}",
    )
    audit(
        db,
        "application.stage_changed",
        actor_id=actor.id,
        organization_id=app.organization_id,
        target_type="application",
        target_id=str(app.id),
        ip=ip,
        previous=previous.value,
        new=stage,
        reason=reason,
        via=via,
    )
    return app
