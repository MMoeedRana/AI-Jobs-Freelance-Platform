"""Job applications: candidate actions and the employer hiring pipeline."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import DB, Ctx, CurrentPrincipal
from app.core.config import get_settings
from app.core.errors import AppError, NotFound
from app.core.redis import enforce_rate_limit
from app.core.security import utcnow
from app.models import (
    TERMINAL_STAGES,
    Application,
    ApplicationStage,
    ApplicationStageEvent,
    Job,
    RecruiterNote,
    User,
)
from app.schemas.marketplace import (
    ApplicationOut,
    ApplyIn,
    JobBrief,
    NoteIn,
    NoteOut,
    ResumeRef,
    StageEventOut,
    StageMove,
)
from app.services import applications as svc
from app.services import marketplace as mk
from app.services.access import ALL_ROLES, HIRING_ROLES, membership, require_member
from app.services.audit import audit
from app.services.messaging import conversation_id_for
from app.services.notify import notify

router = APIRouter(tags=["applications"])

allowed_stages = svc.allowed_stages


async def _serialize(db, apps: list[Application], *, org_view: bool) -> list[ApplicationOut]:
    if not apps:
        return []
    jobs = {
        j.id: j
        for j in (await db.scalars(select(Job).where(Job.id.in_({a.job_id for a in apps})))).all()
    }
    orgs = await mk.orgs_by_id(db, {j.organization_id for j in jobs.values()})
    summaries = await mk.applicant_summaries(db, {a.applicant_id for a in apps}) if org_view else {}
    skills = await mk.job_skills(db, list(jobs)) if org_view else {}
    out = []
    for a in apps:
        job = jobs[a.job_id]
        item = ApplicationOut(
            id=a.id,
            stage=a.stage.value,
            cover_letter=a.cover_letter,
            resume=ResumeRef(id=a.resume_document_id, label=a.resume_label)
            if a.resume_label
            else None,
            created_at=a.created_at,
            stage_changed_at=a.stage_changed_at,
            job=JobBrief(
                id=job.id,
                title=job.title,
                status=job.status.value,
                organization=mk.org_public(orgs[job.organization_id]),
            ),
        )
        if org_view:
            item.applicant = summaries.get(a.applicant_id)
            have = await mk.user_skill_slugs(db, a.applicant_id)
            item.match = mk.job_match(skills.get(job.id, []), have)
            item.allowed_stages = allowed_stages(a.stage)
        out.append(item)
    return out


async def _detail(db, app: Application, *, org_view: bool) -> ApplicationOut:
    item = (await _serialize(db, [app], org_view=org_view))[0]
    rows = await db.execute(
        select(ApplicationStageEvent, User.full_name)
        .outerjoin(User, User.id == ApplicationStageEvent.actor_id)
        .where(ApplicationStageEvent.application_id == app.id)
        .order_by(ApplicationStageEvent.created_at)
    )
    events = []
    for ev, actor in rows.all():
        out = StageEventOut.model_validate(ev)
        # Candidates see the timeline, not internal reasons or who moved them.
        events.append(
            out.model_copy(update={"actor_name": actor})
            if org_view
            else out.model_copy(update={"reason": None})
        )
    item.events = events
    item.conversation_id = await conversation_id_for(db, application_id=app.id)
    if org_view:
        notes = await db.execute(
            select(RecruiterNote, User.full_name)
            .outerjoin(User, User.id == RecruiterNote.author_id)
            .where(RecruiterNote.application_id == app.id)
            .order_by(RecruiterNote.created_at.desc())
        )
        item.notes = [
            NoteOut(id=n.id, body=n.body, created_at=n.created_at, author_name=name)
            for n, name in notes.all()
        ]
    return item


async def _load(db, user: User, app_id: uuid.UUID) -> tuple[Application, bool]:
    """Returns (application, org_view). Applicant or members of the hiring org only."""
    app = await db.get(Application, app_id)
    if app is None:
        raise NotFound("Application not found.")
    if app.applicant_id == user.id:
        return app, False
    if await membership(db, user.id, app.organization_id):
        return app, True
    raise NotFound("Application not found.")


# ── Candidate ──────────────────────────────────────────────────────────────────


@router.post(
    "/jobs/{job_id}/applications",
    response_model=ApplicationOut,
    status_code=201,
    summary="Apply to a job",
)
async def apply(
    job_id: uuid.UUID, data: ApplyIn, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> ApplicationOut:
    user = principal.user
    limit, window = get_settings().rate_limit_write
    await enforce_rate_limit("write", str(user.id), limit, window)
    app = await svc.submit_application(
        db,
        user,
        job_id,
        cover_letter=data.cover_letter,
        resume_document_id=data.resume_document_id,
        ip=ctx.ip,
    )
    await db.commit()
    await db.refresh(app)
    return await _detail(db, app, org_view=False)


@router.get("/me/applications", response_model=list[ApplicationOut], summary="My applications")
async def my_applications(principal: CurrentPrincipal, db: DB) -> list[ApplicationOut]:
    apps = (
        await db.scalars(
            select(Application)
            .where(Application.applicant_id == principal.user.id)
            .order_by(Application.updated_at.desc())
            .limit(200)
        )
    ).all()
    return await _serialize(db, list(apps), org_view=False)


@router.get("/applications/{app_id}", response_model=ApplicationOut, summary="Application detail")
async def application_detail(
    app_id: uuid.UUID, principal: CurrentPrincipal, db: DB
) -> ApplicationOut:
    app, org_view = await _load(db, principal.user, app_id)
    return await _detail(db, app, org_view=org_view)


@router.post(
    "/applications/{app_id}/withdraw",
    response_model=ApplicationOut,
    summary="Withdraw my application",
)
async def withdraw(
    app_id: uuid.UUID, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> ApplicationOut:
    app, org_view = await _load(db, principal.user, app_id)
    if org_view or app.applicant_id != principal.user.id:
        raise NotFound("Application not found.")
    if app.stage in TERMINAL_STAGES:
        raise AppError("This application is already closed.", code="invalid_transition")
    previous = app.stage
    app.stage = ApplicationStage.WITHDRAWN
    app.stage_changed_at = utcnow()
    db.add(
        ApplicationStageEvent(
            application_id=app.id,
            actor_id=principal.user.id,
            from_stage=previous.value,
            to_stage="withdrawn",
        )
    )
    job = await db.get(Job, app.job_id)
    notify(
        db,
        await svc.hiring_contacts(db, job),
        kind="application.withdrawn",
        title=f"{principal.user.full_name} withdrew from {job.title}",
        link=f"/app/hiring/{job.id}",
    )
    audit(
        db,
        "application.stage_changed",
        actor_id=principal.user.id,
        organization_id=app.organization_id,
        target_type="application",
        target_id=str(app.id),
        ip=ctx.ip,
        previous=previous.value,
        new="withdrawn",
    )
    await db.commit()
    await db.refresh(app)
    return await _detail(db, app, org_view=False)


# ── Employer pipeline ──────────────────────────────────────────────────────────


@router.get(
    "/jobs/{job_id}/applications",
    response_model=list[ApplicationOut],
    summary="Applicants for a job",
)
async def job_applications(
    job_id: uuid.UUID,
    principal: CurrentPrincipal,
    db: DB,
    stage: list[str] = Query(default=[]),
    sort: Literal["newest", "match"] = "newest",
) -> list[ApplicationOut]:
    job = await db.get(Job, job_id)
    if job is None:
        raise NotFound("Job not found.")
    await require_member(db, principal.user, job.organization_id, ALL_ROLES, resource="Job")
    stmt = select(Application).where(Application.job_id == job.id)
    valid = [ApplicationStage(s) for s in stage if s in ApplicationStage._value2member_map_]
    if valid:
        stmt = stmt.where(Application.stage.in_(valid))
    apps = (await db.scalars(stmt.order_by(Application.created_at.desc()).limit(500))).all()
    items = await _serialize(db, list(apps), org_view=True)
    if sort == "match":
        items.sort(key=lambda a: a.match.score if a.match else 0, reverse=True)
    return items


@router.post(
    "/applications/{app_id}/stage", response_model=ApplicationOut, summary="Move an applicant"
)
async def move_stage(
    app_id: uuid.UUID, data: StageMove, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> ApplicationOut:
    app = await svc.change_stage(
        db, principal.user, app_id, data.stage, reason=data.reason, ip=ctx.ip
    )
    await db.commit()
    await db.refresh(app)
    return await _detail(db, app, org_view=True)


@router.post(
    "/applications/{app_id}/notes",
    response_model=NoteOut,
    status_code=201,
    summary="Add a private note",
)
async def add_note(app_id: uuid.UUID, data: NoteIn, principal: CurrentPrincipal, db: DB) -> NoteOut:
    app = await db.get(Application, app_id)
    if app is None:
        raise NotFound("Application not found.")
    await require_member(
        db, principal.user, app.organization_id, HIRING_ROLES, resource="Application"
    )
    note = RecruiterNote(application_id=app.id, author_id=principal.user.id, body=data.body.strip())
    db.add(note)
    await db.commit()
    await db.refresh(note)
    return NoteOut(
        id=note.id, body=note.body, created_at=note.created_at, author_name=principal.user.full_name
    )
