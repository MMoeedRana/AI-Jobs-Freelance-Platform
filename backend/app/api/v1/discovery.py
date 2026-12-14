"""Discovery: listings from approved external sources, recommendations and job-fit explanations."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Query, Response
from sqlalchemy import Select, desc, func, or_, select

from app.api.deps import DB, CurrentPrincipal
from app.api.v1.jobs import serialize_jobs
from app.core.errors import NotFound
from app.ml import recommend as rec
from app.models import (
    ExternalJob,
    ExternalJobSkill,
    ExternalJobStatus,
    IngestionSource,
    Job,
    JobStatus,
    Skill,
    Workplace,
)
from app.schemas.data import (
    ExternalJobOut,
    FeedbackIn,
    FitOut,
    FitResponse,
    ModelRef,
    ReasonOut,
    RecommendationOut,
    RecommendationsOut,
    SourceRef,
)
from app.schemas.marketplace import Page, SkillOut
from app.services.access import member_org_ids
from app.services.pagination import next_offset_cursor, offset_from

router = APIRouter(tags=["discovery"])


# ── Serialisation ──────────────────────────────────────────────────────────────


async def serialize_external(
    db, jobs: list[ExternalJob], *, detail: bool = False
) -> list[ExternalJobOut]:
    if not jobs:
        return []
    sources = {
        s.id: s
        for s in (
            await db.scalars(
                select(IngestionSource).where(IngestionSource.id.in_({j.source_id for j in jobs}))
            )
        )
    }
    skills: dict[uuid.UUID, list[SkillOut]] = defaultdict(list)
    for job_id, skill in (
        await db.execute(
            select(ExternalJobSkill.external_job_id, Skill)
            .join(Skill, Skill.id == ExternalJobSkill.skill_id)
            .where(ExternalJobSkill.external_job_id.in_([j.id for j in jobs]))
            .order_by(Skill.name)
        )
    ).all():
        skills[job_id].append(SkillOut.model_validate(skill))
    out = []
    for j in jobs:
        src = sources[j.source_id]
        out.append(
            ExternalJobOut(
                id=j.id,
                title=j.title,
                company_name=j.company_name,
                url=j.url,
                location=j.location,
                workplace=j.workplace.value,
                employment_type=j.employment_type.value if j.employment_type else None,
                seniority=j.seniority.value if j.seniority else None,
                category=j.category,
                salary_min=j.salary_min,
                salary_max=j.salary_max,
                currency=j.currency,
                pay_period=j.pay_period.value if j.pay_period else None,
                description=j.description if detail else None,
                posted_at=j.posted_at,
                first_seen_at=j.first_seen_at,
                status=j.status.value,
                is_demo=j.is_demo,
                skills=skills[j.id],
                source=SourceRef(
                    key=src.key,
                    name=src.name,
                    attribution=src.attribution,
                    homepage_url=src.homepage_url,
                    is_demo=src.is_demo,
                ),
            )
        )
    return out


def _model_ref(info: rec.ModelInfo) -> ModelRef:
    return ModelRef(
        version=info.version,
        dataset_kind=info.dataset_kind,
        fallback=info.fallback,
        notice=info.notice,
        trained_at=info.trained_at,
    )


def _fit_out(fit: rec.Fit, info: rec.ModelInfo) -> FitOut:
    return FitOut(
        score=fit.score,
        band=fit.band,
        band_label=fit.band_label,
        reasons=[ReasonOut(**r.__dict__) for r in fit.reasons],
        matched=fit.matched,
        missing=fit.missing,
        nice_matched=fit.nice_matched,
        model=_model_ref(info),
    )


# ── External jobs ──────────────────────────────────────────────────────────────


@router.get(
    "/external-jobs",
    response_model=Page[ExternalJobOut],
    summary="Search listings from approved external sources",
)
async def search_external(
    db: DB,
    q: str | None = Query(default=None, max_length=200),
    workplace: list[Literal["remote", "hybrid", "onsite"]] = Query(default=[]),
    skills: list[str] = Query(default=[], max_length=10),
    source: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
) -> Page[ExternalJobOut]:
    stmt: Select = select(ExternalJob).where(ExternalJob.status == ExternalJobStatus.ACTIVE)
    rank = None
    if q and q.strip():
        tsq = func.websearch_to_tsquery("english", q.strip())
        rank = func.ts_rank_cd(ExternalJob.search_vector, tsq)
        stmt = stmt.where(ExternalJob.search_vector.op("@@")(tsq))
    if workplace:
        stmt = stmt.where(ExternalJob.workplace.in_([Workplace(w) for w in workplace]))
    if skills:
        stmt = stmt.where(
            ExternalJob.id.in_(
                select(ExternalJobSkill.external_job_id)
                .join(Skill, Skill.id == ExternalJobSkill.skill_id)
                .where(Skill.slug.in_(skills))
            )
        )
    if source:
        stmt = stmt.where(
            ExternalJob.source_id.in_(
                select(IngestionSource.id).where(IngestionSource.key == source)
            )
        )
    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    order = [desc(rank)] if rank is not None else []
    stmt = stmt.order_by(*order, ExternalJob.posted_at.desc().nulls_last(), ExternalJob.id)
    offset = offset_from(cursor)
    rows = list((await db.scalars(stmt.offset(offset).limit(limit + 1))).all())
    return Page(
        items=await serialize_external(db, rows[:limit]),
        next_cursor=next_offset_cursor(offset, limit, len(rows)),
        total=total,
    )


async def _visible_external(db, item_id: uuid.UUID) -> ExternalJob:
    job = await db.get(ExternalJob, item_id)
    if job is None or job.status not in {ExternalJobStatus.ACTIVE, ExternalJobStatus.EXPIRED}:
        raise NotFound("Listing not found.")
    return job


@router.get(
    "/external-jobs/{item_id}", response_model=ExternalJobOut, summary="External listing detail"
)
async def external_detail(item_id: uuid.UUID, db: DB) -> ExternalJobOut:
    job = await _visible_external(db, item_id)
    return (await serialize_external(db, [job], detail=True))[0]


# ── Recommendations ────────────────────────────────────────────────────────────


@router.get(
    "/me/recommendations",
    response_model=RecommendationsOut,
    summary="Jobs suggested for me, with reasons",
)
async def my_recommendations(
    principal: CurrentPrincipal, db: DB, limit: int = Query(default=8, ge=1, le=20)
) -> RecommendationsOut:
    user = principal.user
    scored = await rec.recommend(db, user.id, limit)
    info = scored.model
    jobs = [r.item for r in scored.items if r.kind == "job"]
    ext = [r.item for r in scored.items if r.kind == "external_job"]
    job_out = {
        j.id: j for j in await serialize_jobs(db, jobs, user, await member_org_ids(db, user.id))
    }
    ext_out = {e.id: e for e in await serialize_external(db, ext)}
    items = []
    for rank, r in enumerate(scored.items, start=1):
        items.append(
            RecommendationOut(
                kind=r.kind,
                rank=rank,
                job=job_out.get(r.item.id) if r.kind == "job" else None,
                external_job=ext_out.get(r.item.id) if r.kind == "external_job" else None,
                fit=_fit_out(r.fit, info),
            )
        )
    await rec.log_events(
        db,
        user.id,
        [(r.kind, r.item.id, "impression", r.fit.score, i) for i, r in enumerate(scored.items, 1)],
        version=info.version,
        fallback=info.fallback,
        dedupe_hours=1,
    )
    await db.commit()
    return RecommendationsOut(
        items=items,
        model=_model_ref(info),
        profile_ready=scored.profile_ready,
        generated_at=datetime.now(UTC),
    )


async def _fit_response(db, user_id: uuid.UUID, item) -> FitResponse:
    fit, info = await rec.fit_for(db, user_id, item)
    if fit is None:
        return FitResponse(
            fit=None,
            model=_model_ref(info),
            reason="Add skills to your profile to see how you fit this job.",
        )
    return FitResponse(fit=_fit_out(fit, info), model=_model_ref(info))


@router.get("/jobs/{job_id}/fit", response_model=FitResponse, summary="How I fit this job")
async def job_fit(job_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> FitResponse:
    job = await db.get(Job, job_id)
    if job is None or job.status != JobStatus.PUBLISHED:
        raise NotFound("Job not found.")
    return await _fit_response(db, principal.user.id, job)


@router.get(
    "/external-jobs/{item_id}/fit", response_model=FitResponse, summary="How I fit this listing"
)
async def external_fit(item_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> FitResponse:
    job = await _visible_external(db, item_id)
    return await _fit_response(db, principal.user.id, job)


@router.post("/recommendations/feedback", status_code=204, summary="Feedback on a suggestion")
async def feedback(data: FeedbackIn, principal: CurrentPrincipal, db: DB) -> Response:
    if data.kind == "job":
        exists = await db.scalar(
            select(Job.id).where(Job.id == data.item_id, Job.status == JobStatus.PUBLISHED)
        )
    else:
        exists = await db.scalar(
            select(ExternalJob.id).where(
                ExternalJob.id == data.item_id,
                or_(
                    ExternalJob.status == ExternalJobStatus.ACTIVE,
                    ExternalJob.status == ExternalJobStatus.EXPIRED,
                ),
            )
        )
    if not exists:
        raise NotFound("Listing not found.")
    info, _ = await rec.model_info(db)
    await rec.log_events(
        db,
        principal.user.id,
        [(data.kind, data.item_id, data.action, None, None)],
        version=info.version,
        fallback=info.fallback,
    )
    await db.commit()
    return Response(status_code=204)
