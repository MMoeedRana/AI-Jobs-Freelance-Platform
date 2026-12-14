"""Jobs: public search & detail, saved jobs, and org-side posting lifecycle."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Query, Response
from sqlalchemy import Select, and_, any_, delete, desc, func, or_, select

from app.api.deps import DB, Ctx, CurrentPrincipal, OptionalPrincipal
from app.core.errors import AppError, NotFound
from app.core.security import utcnow
from app.models import (
    Application,
    ApplicationStage,
    EmploymentType,
    Job,
    JobSkill,
    JobStatus,
    PayPeriod,
    RecommendationEvent,
    SavedJob,
    Seniority,
    Skill,
    User,
    Workplace,
)
from app.schemas.marketplace import JobIn, JobOut, JobUpdate, Page, StatusChange
from app.services import marketplace as mk
from app.services.access import ALL_ROLES, HIRING_ROLES, member_org_ids, require_member
from app.services.audit import audit
from app.services.pagination import next_offset_cursor, offset_from
from app.services.quality import check_listing, has_blocking
from app.services.skills import resolve_skills

router = APIRouter(tags=["jobs"])

_EDITABLE = {
    JobStatus.DRAFT,
    JobStatus.PENDING_REVIEW,
    JobStatus.PUBLISHED,
    JobStatus.PAUSED,
    JobStatus.REJECTED,
}
_MANUAL_TRANSITIONS: dict[JobStatus, set[JobStatus]] = {
    JobStatus.PUBLISHED: {JobStatus.PAUSED, JobStatus.CLOSED},
    JobStatus.PAUSED: {JobStatus.CLOSED},
    JobStatus.PENDING_REVIEW: {JobStatus.DRAFT},
    JobStatus.DRAFT: {JobStatus.CLOSED},
    JobStatus.REJECTED: {JobStatus.DRAFT, JobStatus.CLOSED},
}


def _visible_now():
    now = utcnow()
    return and_(
        Job.status == JobStatus.PUBLISHED, or_(Job.closes_at.is_(None), Job.closes_at > now)
    )


async def _set_skills(db, job: Job, required: list[str], nice: list[str]) -> None:
    await db.execute(delete(JobSkill).where(JobSkill.job_id == job.id))
    seen: set[uuid.UUID] = set()
    for flag, names in ((True, required), (False, nice)):
        for skill in await resolve_skills(db, names):
            if skill.id not in seen:
                seen.add(skill.id)
                db.add(JobSkill(job_id=job.id, skill_id=skill.id, required=flag))


def _quality(job: Job) -> list[dict]:
    return check_listing(
        title=job.title, description=job.description, pay_min=job.salary_min, pay_max=job.salary_max
    )


async def _serialize(
    db, jobs: list[Job], viewer: User | None, manage_orgs: set[uuid.UUID]
) -> list[JobOut]:
    if not jobs:
        return []
    ids = [j.id for j in jobs]
    orgs = await mk.orgs_by_id(db, {j.organization_id for j in jobs})
    skills = await mk.job_skills(db, ids)
    saved: set[uuid.UUID] = set()
    applied: dict[uuid.UUID, tuple[uuid.UUID, str]] = {}
    have: set[str] = set()
    if viewer:
        saved = set(
            (
                await db.scalars(
                    select(SavedJob.job_id).where(
                        SavedJob.user_id == viewer.id, SavedJob.job_id.in_(ids)
                    )
                )
            ).all()
        )
        for app_id, job_id, stage in (
            await db.execute(
                select(Application.id, Application.job_id, Application.stage).where(
                    Application.applicant_id == viewer.id, Application.job_id.in_(ids)
                )
            )
        ).all():
            applied[job_id] = (app_id, stage.value)
        have = await mk.user_skill_slugs(db, viewer.id)

    counts: dict[uuid.UUID, dict[str, int]] = {}
    managed = [j.id for j in jobs if j.organization_id in manage_orgs]
    if managed:
        for job_id, stage, n in (
            await db.execute(
                select(Application.job_id, Application.stage, func.count())
                .where(Application.job_id.in_(managed))
                .group_by(Application.job_id, Application.stage)
            )
        ).all():
            counts.setdefault(job_id, {})[stage.value] = n

    out = []
    for job in jobs:
        manage = job.organization_id in manage_orgs
        extra: dict = {}
        if viewer:
            extra["saved"] = job.id in saved
            if job.id in applied:
                extra["application_id"], extra["application_stage"] = applied[job.id]
            if not manage:
                extra["match"] = mk.job_match(skills.get(job.id, []), have)
        if manage:
            stage_counts = counts.get(job.id, {})
            extra["stage_counts"] = stage_counts
            extra["applicant_count"] = sum(
                n for s, n in stage_counts.items() if s != ApplicationStage.WITHDRAWN.value
            )
        out.append(
            mk.build_job_out(
                job, orgs[job.organization_id], skills.get(job.id, []), manage=manage, **extra
            )
        )
    return out


serialize_jobs = _serialize


async def _manage_orgs(db, viewer: User | None) -> set[uuid.UUID]:
    return set() if viewer is None else await member_org_ids(db, viewer.id)


# ── Public search ──────────────────────────────────────────────────────────────


@router.get("/jobs", response_model=Page[JobOut], summary="Search published jobs")
async def search_jobs(
    db: DB,
    viewer: OptionalPrincipal,
    q: str | None = Query(default=None, max_length=200),
    workplace: list[Literal["remote", "hybrid", "onsite"]] = Query(default=[]),
    employment_type: list[
        Literal["full_time", "part_time", "contract", "internship", "temporary"]
    ] = Query(default=[]),
    seniority: list[Literal["intern", "junior", "mid", "senior", "lead", "executive"]] = Query(
        default=[]
    ),
    location: str | None = Query(default=None, max_length=120),
    skills: list[str] = Query(default=[], max_length=10),
    min_salary: Decimal | None = Query(default=None, ge=0),
    organization_id: uuid.UUID | None = None,
    sort: Literal["relevance", "newest", "salary"] = "relevance",
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
) -> Page[JobOut]:
    stmt: Select = select(Job).where(_visible_now())
    rank = None
    if q and q.strip():
        tsq = func.websearch_to_tsquery("english", q.strip())
        rank = func.ts_rank_cd(Job.search_vector, tsq)
        skill_hit = Job.id.in_(
            select(JobSkill.job_id)
            .join(Skill, Skill.id == JobSkill.skill_id)
            .where(
                or_(
                    func.lower(Skill.name) == q.strip().lower(),
                    any_(Skill.aliases) == q.strip().lower(),
                )
            )
        )
        stmt = stmt.where(or_(Job.search_vector.op("@@")(tsq), skill_hit))
    if workplace:
        stmt = stmt.where(Job.workplace.in_([Workplace(w) for w in workplace]))
    if employment_type:
        stmt = stmt.where(Job.employment_type.in_([EmploymentType(e) for e in employment_type]))
    if seniority:
        stmt = stmt.where(Job.seniority.in_([Seniority(s) for s in seniority]))
    if location and location.strip():
        term = location.strip().replace("%", "").replace("_", "")
        stmt = stmt.where(Job.location.ilike(f"%{term}%"))
    if skills:
        stmt = stmt.where(
            Job.id.in_(
                select(JobSkill.job_id)
                .join(Skill, Skill.id == JobSkill.skill_id)
                .where(Skill.slug.in_(skills))
            )
        )
    if min_salary is not None:
        stmt = stmt.where(func.coalesce(Job.salary_max, Job.salary_min) >= min_salary)
    if organization_id:
        stmt = stmt.where(Job.organization_id == organization_id)

    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    if sort == "salary":
        stmt = stmt.order_by(
            desc(func.coalesce(Job.salary_max, Job.salary_min)).nulls_last(), Job.id
        )
    elif sort == "relevance" and rank is not None:
        stmt = stmt.order_by(desc(rank), Job.published_at.desc(), Job.id)
    else:
        stmt = stmt.order_by(Job.published_at.desc(), Job.id)
    offset = offset_from(cursor)
    jobs = list((await db.scalars(stmt.offset(offset).limit(limit + 1))).all())
    user = viewer.user if viewer else None
    items = await _serialize(db, jobs[:limit], user, await _manage_orgs(db, user))
    return Page(items=items, next_cursor=next_offset_cursor(offset, limit, len(jobs)), total=total)


@router.get("/jobs/{job_id}", response_model=JobOut, summary="Job detail")
async def job_detail(job_id: uuid.UUID, db: DB, viewer: OptionalPrincipal) -> JobOut:
    job = await db.get(Job, job_id)
    if job is None:
        raise NotFound("Job not found.")
    user = viewer.user if viewer else None
    orgs = await _manage_orgs(db, user)
    visible = job.status == JobStatus.PUBLISHED or job.organization_id in orgs
    if not visible and user is not None:
        # Applicants can still read a job they applied to after it is paused or closed.
        visible = bool(
            await db.scalar(
                select(Application.id).where(
                    Application.job_id == job.id, Application.applicant_id == user.id
                )
            )
        )
    if not visible:
        raise NotFound("Job not found.")
    return (await _serialize(db, [job], user, orgs))[0]


# ── Saved jobs ──────────────────────────────────────────────────────────────────


@router.put("/jobs/{job_id}/save", status_code=204, summary="Save a job")
async def save_job(job_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Response:
    job = await db.get(Job, job_id)
    if job is None or job.status != JobStatus.PUBLISHED:
        raise NotFound("Job not found.")
    if not await db.get(SavedJob, (principal.user.id, job_id)):
        db.add(SavedJob(user_id=principal.user.id, job_id=job_id))
        db.add(
            RecommendationEvent(
                user_id=principal.user.id, item_kind="job", item_id=job_id, action="save"
            )
        )
        await db.commit()
    return Response(status_code=204)


@router.delete("/jobs/{job_id}/save", status_code=204, summary="Unsave a job")
async def unsave_job(job_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Response:
    await db.execute(
        delete(SavedJob).where(SavedJob.user_id == principal.user.id, SavedJob.job_id == job_id)
    )
    await db.commit()
    return Response(status_code=204)


@router.get("/me/saved-jobs", response_model=list[JobOut], summary="My saved jobs")
async def saved_jobs(principal: CurrentPrincipal, db: DB) -> list[JobOut]:
    jobs = (
        await db.scalars(
            select(Job)
            .join(SavedJob, SavedJob.job_id == Job.id)
            .where(SavedJob.user_id == principal.user.id)
            .order_by(SavedJob.created_at.desc())
            .limit(200)
        )
    ).all()
    return await _serialize(db, list(jobs), principal.user, await _manage_orgs(db, principal.user))


# ── Org-side management ────────────────────────────────────────────────────────


async def _job_for(db, user: User, job_id: uuid.UUID, roles=HIRING_ROLES) -> Job:
    job = await db.get(Job, job_id)
    if job is None:
        raise NotFound("Job not found.")
    await require_member(db, user, job.organization_id, roles, resource="Job")
    return job


@router.get(
    "/orgs/{org_id}/jobs", response_model=list[JobOut], summary="Workspace jobs (all statuses)"
)
async def org_jobs(
    org_id: uuid.UUID,
    principal: CurrentPrincipal,
    db: DB,
    status: list[str] = Query(default=[]),
) -> list[JobOut]:
    await require_member(db, principal.user, org_id, ALL_ROLES)
    stmt = select(Job).where(Job.organization_id == org_id)
    valid = [JobStatus(s) for s in status if s in JobStatus._value2member_map_]
    if valid:
        stmt = stmt.where(Job.status.in_(valid))
    jobs = (await db.scalars(stmt.order_by(Job.updated_at.desc()).limit(200))).all()
    return await _serialize(db, list(jobs), principal.user, {org_id})


@router.post(
    "/orgs/{org_id}/jobs", response_model=JobOut, status_code=201, summary="Create a job draft"
)
async def create_job(
    org_id: uuid.UUID, data: JobIn, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> JobOut:
    await require_member(db, principal.user, org_id, HIRING_ROLES)
    job = Job(
        organization_id=org_id,
        created_by_id=principal.user.id,
        title=data.title,
        description=data.description,
        employment_type=EmploymentType(data.employment_type),
        workplace=Workplace(data.workplace),
        location=data.location,
        seniority=Seniority(data.seniority),
        salary_min=data.salary_min,
        salary_max=data.salary_max,
        currency=data.currency,
        pay_period=PayPeriod(data.pay_period),
        closes_at=data.closes_at,
        status=JobStatus.DRAFT,
    )
    job.quality_flags = _quality(job)
    db.add(job)
    await db.flush()
    await _set_skills(db, job, data.skills, data.nice_to_have)
    audit(
        db,
        "job.created",
        actor_id=principal.user.id,
        organization_id=org_id,
        target_type="job",
        target_id=str(job.id),
        ip=ctx.ip,
    )
    await db.commit()
    await db.refresh(job)
    return (await _serialize(db, [job], principal.user, {org_id}))[0]


@router.patch("/jobs/{job_id}", response_model=JobOut, summary="Edit a job")
async def update_job(
    job_id: uuid.UUID, data: JobUpdate, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> JobOut:
    job = await _job_for(db, principal.user, job_id)
    if job.status not in _EDITABLE:
        raise AppError("Closed jobs can no longer be edited.", code="job_closed")
    changes = data.model_dump(exclude_unset=True)
    skills = changes.pop("skills", None)
    nice = changes.pop("nice_to_have", None)
    enums = {
        "employment_type": EmploymentType,
        "workplace": Workplace,
        "seniority": Seniority,
        "pay_period": PayPeriod,
    }
    for key, value in changes.items():
        if value is None and key in {
            "title",
            "description",
            "employment_type",
            "workplace",
            "seniority",
            "currency",
            "pay_period",
        }:
            continue
        setattr(job, key, enums[key](value) if key in enums and value is not None else value)
    if (
        job.salary_min is not None
        and job.salary_max is not None
        and job.salary_min > job.salary_max
    ):
        raise AppError(
            "Minimum salary must not exceed the maximum.", code="validation_error", status_code=422
        )
    if job.workplace != Workplace.REMOTE and not job.location:
        raise AppError(
            "Add a location for hybrid or on-site roles.", code="validation_error", status_code=422
        )
    if skills is not None or nice is not None:
        current = await mk.job_skills(db, [job.id])
        cur = current.get(job.id, [])
        await _set_skills(
            db,
            job,
            skills if skills is not None else [s.name for s in cur if s.required],
            nice if nice is not None else [s.name for s in cur if not s.required],
        )
    job.quality_flags = _quality(job)
    previous = job.status
    if job.status == JobStatus.PUBLISHED and has_blocking(job.quality_flags):
        # Edits can't sneak risky content past moderation.
        job.status = JobStatus.PENDING_REVIEW
    audit(
        db,
        "job.updated",
        actor_id=principal.user.id,
        organization_id=job.organization_id,
        target_type="job",
        target_id=str(job.id),
        ip=ctx.ip,
        fields=sorted([*changes, *(["skills"] if skills is not None or nice is not None else [])]),
        previous_status=previous.value,
        new_status=job.status.value,
    )
    await db.commit()
    await db.refresh(job)
    return (await _serialize(db, [job], principal.user, {job.organization_id}))[0]


@router.post(
    "/jobs/{job_id}/publish", response_model=JobOut, summary="Publish (or submit for review)"
)
async def publish_job(job_id: uuid.UUID, principal: CurrentPrincipal, db: DB, ctx: Ctx) -> JobOut:
    job = await _job_for(db, principal.user, job_id)
    if job.status not in {JobStatus.DRAFT, JobStatus.PAUSED, JobStatus.REJECTED}:
        raise AppError(
            f"A {job.status.value.replace('_', ' ')} job can't be published.",
            code="invalid_transition",
        )
    has_skills = await db.scalar(
        select(func.count()).select_from(JobSkill).where(JobSkill.job_id == job.id)
    )
    if not has_skills:
        raise AppError("Tag at least one required skill before publishing.", code="skills_required")
    job.quality_flags = _quality(job)
    previous = job.status
    if has_blocking(job.quality_flags):
        job.status = JobStatus.PENDING_REVIEW
    else:
        job.status = JobStatus.PUBLISHED
        job.published_at = job.published_at or utcnow()
        job.moderation_note = None
    audit(
        db,
        "job.status_changed",
        actor_id=principal.user.id,
        organization_id=job.organization_id,
        target_type="job",
        target_id=str(job.id),
        ip=ctx.ip,
        previous=previous.value,
        new=job.status.value,
        reason="publish",
    )
    await db.commit()
    await db.refresh(job)
    return (await _serialize(db, [job], principal.user, {job.organization_id}))[0]


@router.post(
    "/jobs/{job_id}/status", response_model=JobOut, summary="Pause, close or withdraw a job"
)
async def change_job_status(
    job_id: uuid.UUID, data: StatusChange, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> JobOut:
    job = await _job_for(db, principal.user, job_id)
    try:
        target = JobStatus(data.status)
    except ValueError as exc:
        raise AppError("Unknown status.", code="invalid_transition") from exc
    if target not in _MANUAL_TRANSITIONS.get(job.status, set()):
        raise AppError(
            f"Can't move a {job.status.value.replace('_', ' ')} job to {target.value.replace('_', ' ')}.",
            code="invalid_transition",
        )
    previous = job.status
    job.status = target
    audit(
        db,
        "job.status_changed",
        actor_id=principal.user.id,
        organization_id=job.organization_id,
        target_type="job",
        target_id=str(job.id),
        ip=ctx.ip,
        previous=previous.value,
        new=target.value,
        reason=data.reason,
    )
    await db.commit()
    await db.refresh(job)
    return (await _serialize(db, [job], principal.user, {job.organization_id}))[0]
