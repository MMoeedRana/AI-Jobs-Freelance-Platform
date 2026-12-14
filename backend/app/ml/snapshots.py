"""Build feature snapshots from database rows (profiles, platform jobs, external jobs)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.features import CandidateSnapshot, JobSnapshot
from app.models import (
    Experience,
    ExternalJob,
    ExternalJobSkill,
    Job,
    JobSkill,
    ProfileSkill,
    Skill,
    TalentProfile,
)


def _f(v) -> float | None:
    return float(v) if v is not None else None


async def candidate_snapshots(
    db: AsyncSession, user_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, CandidateSnapshot]:
    ids = list(set(user_ids))
    if not ids:
        return {}
    profiles = {
        p.user_id: p
        for p in (await db.scalars(select(TalentProfile).where(TalentProfile.user_id.in_(ids))))
    }
    skills: dict[uuid.UUID, dict[str, int]] = defaultdict(dict)
    names: dict[uuid.UUID, list[str]] = defaultdict(list)
    for uid, level, slug, name in (
        await db.execute(
            select(ProfileSkill.user_id, ProfileSkill.level, Skill.slug, Skill.name)
            .join(Skill, Skill.id == ProfileSkill.skill_id)
            .where(ProfileSkill.user_id.in_(ids))
        )
    ).all():
        skills[uid][slug] = level
        names[uid].append(name)
    titles: dict[uuid.UUID, list[str]] = defaultdict(list)
    for uid, title in (
        await db.execute(
            select(Experience.user_id, Experience.title)
            .where(Experience.user_id.in_(ids))
            .order_by(Experience.start_date.desc())
        )
    ).all():
        titles[uid].append(title)

    out = {}
    for uid in ids:
        p = profiles.get(uid)
        text = " ".join(
            x for x in (p.headline if p else None, p.summary if p else None, *titles[uid][:5]) if x
        )
        out[uid] = CandidateSnapshot(
            skills=dict(skills[uid]),
            skill_names=tuple(names[uid]),
            years=p.years_experience if p else None,
            text=text[:4000],
            workplaces=tuple(p.workplace_preferences or ()) if p else (),
            location=p.location if p else None,
            pay_min=_f(p.expected_pay_min) if p else None,
            currency=p.currency if p and p.expected_pay_min is not None else None,
            pay_period=p.pay_period.value if p and p.expected_pay_min is not None else None,
        )
    return out


async def job_snapshots(db: AsyncSession, jobs: Sequence[Job]) -> dict[uuid.UUID, JobSnapshot]:
    if not jobs:
        return {}
    req: dict[uuid.UUID, list[str]] = defaultdict(list)
    nice: dict[uuid.UUID, list[str]] = defaultdict(list)
    names: dict[uuid.UUID, dict[str, str]] = defaultdict(dict)
    for job_id, required, slug, name in (
        await db.execute(
            select(JobSkill.job_id, JobSkill.required, Skill.slug, Skill.name)
            .join(Skill, Skill.id == JobSkill.skill_id)
            .where(JobSkill.job_id.in_([j.id for j in jobs]))
        )
    ).all():
        (req if required else nice)[job_id].append(slug)
        names[job_id][slug] = name
    return {
        j.id: JobSnapshot(
            required=tuple(req[j.id]),
            nice=tuple(nice[j.id]),
            title=j.title,
            text=f"{j.title}. {j.description}"[:6000],
            seniority=j.seniority.value,
            workplace=j.workplace.value,
            location=j.location,
            salary_min=_f(j.salary_min),
            salary_max=_f(j.salary_max),
            currency=j.currency,
            pay_period=j.pay_period.value,
            skill_names=names[j.id],
        )
        for j in jobs
    }


async def external_job_snapshots(
    db: AsyncSession, jobs: Sequence[ExternalJob]
) -> dict[uuid.UUID, JobSnapshot]:
    """External listings rarely separate required from nice-to-have: all tagged skills count as
    required, which is the conservative choice (it can only lower a score)."""
    if not jobs:
        return {}
    req: dict[uuid.UUID, list[str]] = defaultdict(list)
    names: dict[uuid.UUID, dict[str, str]] = defaultdict(dict)
    for job_id, slug, name in (
        await db.execute(
            select(ExternalJobSkill.external_job_id, Skill.slug, Skill.name)
            .join(Skill, Skill.id == ExternalJobSkill.skill_id)
            .where(ExternalJobSkill.external_job_id.in_([j.id for j in jobs]))
        )
    ).all():
        req[job_id].append(slug)
        names[job_id][slug] = name
    return {
        j.id: JobSnapshot(
            required=tuple(req[j.id]),
            title=j.title,
            text=f"{j.title}. {j.description}"[:6000],
            seniority=j.seniority.value if j.seniority else None,
            workplace=j.workplace.value,
            location=j.location,
            salary_min=_f(j.salary_min),
            salary_max=_f(j.salary_max),
            currency=j.currency,
            pay_period=j.pay_period.value if j.pay_period else None,
            skill_names=names[j.id],
        )
        for j in jobs
    }
