"""One read-only search across published jobs, approved partner listings and open projects.

Used by the job discovery agent. Visibility rules are the same as the public search pages:
published and not closed jobs, active listings from approved sources, open projects. Each result
carries the searching user's fit: the job-fit model for jobs and partner listings, skill overlap
for projects.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Select, and_, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utcnow
from app.ml.recommend import score_pairs
from app.ml.snapshots import candidate_snapshots, external_job_snapshots, job_snapshots
from app.models import (
    ExternalJob,
    ExternalJobSkill,
    ExternalJobStatus,
    Job,
    JobSkill,
    JobStatus,
    Project,
    ProjectSkill,
    ProjectStatus,
    SavedJob,
    Seniority,
    Skill,
    Workplace,
)
from app.services import marketplace as mk


@dataclass
class Filters:
    kind: str = "both"  # jobs | projects | both
    keywords: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)  # taxonomy slugs
    workplace: str | None = None
    location: str | None = None
    min_salary: Decimal | None = None
    min_budget: Decimal | None = None
    seniority: str | None = None


@dataclass
class Listing:
    kind: str  # job | partner | project
    id: uuid.UUID
    title: str
    organization: str
    link: str
    workplace: str | None = None
    location: str | None = None
    seniority: str | None = None
    pay_min: Decimal | None = None
    pay_max: Decimal | None = None
    currency: str | None = None
    pay_period: str | None = None  # year | month | hour… ; "fixed"/"hourly" for projects
    skills: list[tuple[str, str]] = field(default_factory=list)
    posted_at: datetime | None = None
    relevance: float = 0.0
    fit_score: float | None = None
    fit_band: str | None = None
    fit_label: str | None = None
    matched: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    saved: bool = False


def _tsquery(keywords: list[str]):
    words = [k.strip() for k in keywords if k.strip()]
    if not words:
        return None
    return func.websearch_to_tsquery("english", " or ".join(words))


def _like(term: str) -> str:
    return "%" + term.strip().replace("%", "").replace("_", "") + "%"


def _text_or_skills(stmt: Select, vector, skill_ids, f: Filters) -> tuple[Select, object]:
    tsq = _tsquery(f.keywords)
    conds = []
    rank = None
    if tsq is not None:
        rank = func.ts_rank_cd(vector, tsq)
        conds.append(vector.op("@@")(tsq))
    if f.skills:
        conds.append(skill_ids)
    if conds:
        stmt = stmt.where(or_(*conds))
    return stmt, rank


async def _jobs(db: AsyncSession, f: Filters, limit: int) -> list[Listing]:
    now = utcnow()
    stmt = select(Job).where(
        Job.status == JobStatus.PUBLISHED, or_(Job.closes_at.is_(None), Job.closes_at > now)
    )
    skill_hit = Job.id.in_(
        select(JobSkill.job_id)
        .join(Skill, Skill.id == JobSkill.skill_id)
        .where(Skill.slug.in_(f.skills))
    )
    stmt, rank = _text_or_skills(stmt, Job.search_vector, skill_hit, f)
    if f.workplace:
        stmt = stmt.where(Job.workplace == Workplace(f.workplace))
    if f.seniority:
        stmt = stmt.where(Job.seniority == Seniority(f.seniority))
    if f.location:
        stmt = stmt.where(
            or_(Job.location.ilike(_like(f.location)), Job.workplace == Workplace.REMOTE)
        )
    if f.min_salary is not None:
        stmt = stmt.where(func.coalesce(Job.salary_max, Job.salary_min) >= f.min_salary)
    order = [desc(rank)] if rank is not None else []
    jobs = (
        await db.scalars(stmt.order_by(*order, Job.published_at.desc(), Job.id).limit(limit))
    ).all()
    if not jobs:
        return []
    orgs = await mk.orgs_by_id(db, {j.organization_id for j in jobs})
    skills = await mk.job_skills(db, [j.id for j in jobs])
    return [
        Listing(
            kind="job",
            id=j.id,
            title=j.title,
            organization=orgs[j.organization_id].name,
            link=f"/app/jobs/{j.id}",
            workplace=j.workplace.value,
            location=j.location,
            seniority=j.seniority.value,
            pay_min=j.salary_min,
            pay_max=j.salary_max,
            currency=j.currency,
            pay_period=j.pay_period.value,
            skills=[(s.slug, s.name) for s in skills.get(j.id, [])],
            posted_at=j.published_at,
        )
        for j in jobs
    ]


async def _partner(db: AsyncSession, f: Filters, limit: int) -> list[Listing]:
    stmt = select(ExternalJob).where(ExternalJob.status == ExternalJobStatus.ACTIVE)
    skill_hit = ExternalJob.id.in_(
        select(ExternalJobSkill.external_job_id)
        .join(Skill, Skill.id == ExternalJobSkill.skill_id)
        .where(Skill.slug.in_(f.skills))
    )
    stmt, rank = _text_or_skills(stmt, ExternalJob.search_vector, skill_hit, f)
    if f.workplace:
        stmt = stmt.where(ExternalJob.workplace == Workplace(f.workplace))
    if f.seniority:
        stmt = stmt.where(ExternalJob.seniority == Seniority(f.seniority))
    if f.location:
        stmt = stmt.where(
            or_(
                ExternalJob.location.ilike(_like(f.location)),
                ExternalJob.workplace == Workplace.REMOTE,
            )
        )
    if f.min_salary is not None:
        stmt = stmt.where(
            func.coalesce(ExternalJob.salary_max, ExternalJob.salary_min) >= f.min_salary
        )
    order = [desc(rank)] if rank is not None else []
    rows = (
        await db.scalars(
            stmt.order_by(*order, ExternalJob.posted_at.desc().nulls_last(), ExternalJob.id).limit(
                limit
            )
        )
    ).all()
    if not rows:
        return []
    skill_rows = await db.execute(
        select(ExternalJobSkill.external_job_id, Skill.slug, Skill.name)
        .join(Skill, Skill.id == ExternalJobSkill.skill_id)
        .where(ExternalJobSkill.external_job_id.in_([r.id for r in rows]))
    )
    by: dict[uuid.UUID, list[tuple[str, str]]] = {}
    for jid, slug, name in skill_rows.all():
        by.setdefault(jid, []).append((slug, name))
    return [
        Listing(
            kind="partner",
            id=r.id,
            title=r.title,
            organization=r.company_name,
            link=f"/app/jobs/partner/{r.id}",
            workplace=r.workplace.value,
            location=r.location,
            seniority=r.seniority.value if r.seniority else None,
            pay_min=r.salary_min,
            pay_max=r.salary_max,
            currency=r.currency,
            pay_period=r.pay_period.value if r.pay_period else None,
            skills=by.get(r.id, []),
            posted_at=r.posted_at,
        )
        for r in rows
    ]


async def _projects(db: AsyncSession, f: Filters, limit: int) -> list[Listing]:
    stmt = select(Project).where(Project.status == ProjectStatus.OPEN)
    skill_hit = Project.id.in_(
        select(ProjectSkill.project_id)
        .join(Skill, Skill.id == ProjectSkill.skill_id)
        .where(Skill.slug.in_(f.skills))
    )
    stmt, rank = _text_or_skills(stmt, Project.search_vector, skill_hit, f)
    if f.min_budget is not None:
        stmt = stmt.where(func.coalesce(Project.budget_max, Project.budget_min) >= f.min_budget)
    order = [desc(rank)] if rank is not None else []
    rows = (
        await db.scalars(
            stmt.order_by(*order, Project.published_at.desc().nulls_last(), Project.id).limit(limit)
        )
    ).all()
    if not rows:
        return []
    orgs = await mk.orgs_by_id(db, {p.organization_id for p in rows})
    skills = await mk.project_skills(db, [p.id for p in rows])
    return [
        Listing(
            kind="project",
            id=p.id,
            title=p.title,
            organization=orgs[p.organization_id].name,
            link=f"/app/projects/{p.id}",
            workplace="remote",
            pay_min=p.budget_min,
            pay_max=p.budget_max,
            currency=p.currency,
            pay_period=p.budget_type.value,
            skills=[(s.slug, s.name) for s in skills.get(p.id, [])],
            posted_at=p.published_at,
        )
        for p in rows
    ]


async def _attach_fit(db: AsyncSession, user_id: uuid.UUID, items: list[Listing]) -> None:
    snaps = await candidate_snapshots(db, [user_id])
    candidate = snaps[user_id]
    have = await mk.user_skill_slugs(db, user_id)
    jobs = [i for i in items if i.kind == "job"]
    partner = [i for i in items if i.kind == "partner"]
    if jobs:
        rows = (await db.scalars(select(Job).where(Job.id.in_([i.id for i in jobs])))).all()
        js = await job_snapshots(db, list(rows))
        saved = set(
            (
                await db.scalars(
                    select(SavedJob.job_id).where(
                        and_(SavedJob.user_id == user_id, SavedJob.job_id.in_([i.id for i in jobs]))
                    )
                )
            ).all()
        )
        await _score(db, candidate, jobs, js)
        for i in jobs:
            i.saved = i.id in saved
    if partner:
        rows = (
            await db.scalars(select(ExternalJob).where(ExternalJob.id.in_([i.id for i in partner])))
        ).all()
        await _score(db, candidate, partner, await external_job_snapshots(db, list(rows)))
    for i in items:
        if i.kind == "project" and i.skills:
            m = mk.compute_match(i.skills, [], have)
            i.matched, i.missing = m.matched, m.missing
            i.fit_score = round(m.score / 100, 3)


async def _score(db, candidate, items: list[Listing], snaps: dict) -> None:
    if not candidate.skills:
        return
    scorable = [i for i in items if i.id in snaps and snaps[i.id].required]
    if not scorable:
        return
    fits, _info = await score_pairs(db, candidate, [snaps[i.id] for i in scorable])
    for i, fit in zip(scorable, fits, strict=True):
        i.fit_score, i.fit_band, i.fit_label = fit.score, fit.band, fit.band_label
        i.matched, i.missing = fit.matched, fit.missing


async def search_listings(
    db: AsyncSession, user_id: uuid.UUID, f: Filters, *, per_kind: int = 6
) -> list[Listing]:
    items: list[Listing] = []
    if f.kind in ("jobs", "both"):
        items += await _jobs(db, f, per_kind)
        items += await _partner(db, f, per_kind)
    if f.kind in ("projects", "both"):
        items += await _projects(db, f, per_kind)
    if items:
        await _attach_fit(db, user_id, items)
    return items
