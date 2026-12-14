"""Shared loaders/serializers for marketplace routers (batch-loaded to avoid N+1 queries)."""

from __future__ import annotations

import uuid
from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Education,
    Experience,
    Job,
    JobSkill,
    Organization,
    ProfileSkill,
    Project,
    ProjectSkill,
    Skill,
    TalentProfile,
    User,
)
from app.schemas.marketplace import (
    ApplicantSummary,
    JobOut,
    JobSkillOut,
    OrgPublic,
    ProjectOut,
    SkillMatch,
    SkillOut,
)


def org_public(org: Organization) -> OrgPublic:
    return OrgPublic.model_validate(org, from_attributes=True)


async def orgs_by_id(db: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, Organization]:
    if not ids:
        return {}
    rows = await db.scalars(select(Organization).where(Organization.id.in_(ids)))
    return {o.id: o for o in rows.all()}


async def job_skills(
    db: AsyncSession, job_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[JobSkillOut]]:
    out: dict[uuid.UUID, list[JobSkillOut]] = defaultdict(list)
    if not job_ids:
        return out
    rows = await db.execute(
        select(JobSkill.job_id, JobSkill.required, Skill)
        .join(Skill, Skill.id == JobSkill.skill_id)
        .where(JobSkill.job_id.in_(job_ids))
        .order_by(JobSkill.required.desc(), Skill.name)
    )
    for job_id, required, skill in rows.all():
        out[job_id].append(
            JobSkillOut(
                id=skill.id,
                name=skill.name,
                slug=skill.slug,
                category=skill.category,
                required=required,
            )
        )
    return out


async def project_skills(db: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, list[SkillOut]]:
    out: dict[uuid.UUID, list[SkillOut]] = defaultdict(list)
    if not ids:
        return out
    rows = await db.execute(
        select(ProjectSkill.project_id, Skill)
        .join(Skill, Skill.id == ProjectSkill.skill_id)
        .where(ProjectSkill.project_id.in_(ids))
        .order_by(Skill.name)
    )
    for pid, skill in rows.all():
        out[pid].append(SkillOut.model_validate(skill))
    return out


async def user_skill_slugs(db: AsyncSession, user_id: uuid.UUID) -> set[str]:
    rows = await db.scalars(
        select(Skill.slug)
        .join(ProfileSkill, ProfileSkill.skill_id == Skill.id)
        .where(ProfileSkill.user_id == user_id)
    )
    return set(rows.all())


async def users_skill_names(
    db: AsyncSession, user_ids: set[uuid.UUID]
) -> dict[uuid.UUID, list[str]]:
    out: dict[uuid.UUID, list[str]] = defaultdict(list)
    if not user_ids:
        return out
    rows = await db.execute(
        select(ProfileSkill.user_id, Skill.name, Skill.slug)
        .join(Skill, Skill.id == ProfileSkill.skill_id)
        .where(ProfileSkill.user_id.in_(user_ids))
        .order_by(ProfileSkill.level.desc(), Skill.name)
    )
    for uid, name, _slug in rows.all():
        out[uid].append(name)
    return out


def compute_match(
    required: list[tuple[str, str]], nice: list[tuple[str, str]], have: set[str]
) -> SkillMatch:
    """required/nice are (slug, name) pairs. Score = share of required skills covered."""
    matched = [n for s, n in required if s in have]
    missing = [n for s, n in required if s not in have]
    nice_matched = [n for s, n in nice if s in have]
    if required:
        score = round(100 * len(matched) / len(required))
        explanation = f"You list {len(matched)} of {len(required)} required skills"
        explanation += f" and {len(nice_matched)} nice-to-have." if nice else "."
    else:
        score = 0
        explanation = "This listing has no required skills tagged yet."
    if not have:
        explanation = "Add skills to your profile to see how you match."
    return SkillMatch(
        matched=matched,
        missing=missing,
        nice_matched=nice_matched,
        score=score,
        explanation=explanation,
    )


def job_match(skills: list[JobSkillOut], have: set[str]) -> SkillMatch:
    return compute_match(
        [(s.slug, s.name) for s in skills if s.required],
        [(s.slug, s.name) for s in skills if not s.required],
        have,
    )


def build_job_out(
    job: Job, org: Organization, skills: list[JobSkillOut], *, manage: bool = False, **extra
) -> JobOut:
    data = {
        "id": job.id,
        "title": job.title,
        "description": job.description,
        "employment_type": job.employment_type.value,
        "workplace": job.workplace.value,
        "location": job.location,
        "seniority": job.seniority.value,
        "salary_min": job.salary_min,
        "salary_max": job.salary_max,
        "currency": job.currency,
        "pay_period": job.pay_period.value,
        "status": job.status.value,
        "is_demo": job.is_demo,
        "published_at": job.published_at,
        "closes_at": job.closes_at,
        "created_at": job.created_at,
        "organization": org_public(org),
        "skills": skills,
        "can_manage": manage,
    }
    if manage:
        data["quality_flags"] = job.quality_flags
        data["moderation_note"] = job.moderation_note
    data.update(extra)
    return JobOut(**data)


def build_project_out(
    p: Project, org: Organization, skills: list[SkillOut], *, manage: bool = False, **extra
) -> ProjectOut:
    data = {
        "id": p.id,
        "title": p.title,
        "description": p.description,
        "budget_type": p.budget_type.value,
        "budget_min": p.budget_min,
        "budget_max": p.budget_max,
        "currency": p.currency,
        "duration_weeks": p.duration_weeks,
        "status": p.status.value,
        "is_demo": p.is_demo,
        "published_at": p.published_at,
        "created_at": p.created_at,
        "organization": org_public(org),
        "skills": skills,
        "can_manage": manage,
    }
    if manage:
        data["quality_flags"] = p.quality_flags
        data["moderation_note"] = p.moderation_note
    data.update(extra)
    return ProjectOut(**data)


async def applicant_summaries(
    db: AsyncSession, user_ids: set[uuid.UUID]
) -> dict[uuid.UUID, ApplicantSummary]:
    if not user_ids:
        return {}
    rows = await db.execute(
        select(User, TalentProfile)
        .outerjoin(TalentProfile, TalentProfile.user_id == User.id)
        .where(User.id.in_(user_ids))
    )
    skills = await users_skill_names(db, user_ids)
    out = {}
    for user, prof in rows.all():
        out[user.id] = ApplicantSummary(
            user_id=user.id,
            full_name=user.full_name,
            headline=prof.headline if prof else None,
            location=prof.location if prof else None,
            years_experience=prof.years_experience if prof else None,
            skills=skills.get(user.id, [])[:12],
        )
    return out


async def profile_completeness(db: AsyncSession, user_id: uuid.UUID) -> int:
    prof = await db.get(TalentProfile, user_id)
    skills = await db.scalar(
        select(func.count()).select_from(ProfileSkill).where(ProfileSkill.user_id == user_id)
    )
    exps = await db.scalar(
        select(func.count()).select_from(Experience).where(Experience.user_id == user_id)
    )
    edus = await db.scalar(
        select(func.count()).select_from(Education).where(Education.user_id == user_id)
    )
    return completeness_score(prof, skills or 0, exps or 0, edus or 0)


def completeness_score(prof: TalentProfile | None, skills: int, exps: int, edus: int) -> int:
    checks = [
        bool(prof and prof.headline),
        bool(prof and prof.summary and len(prof.summary) >= 80),
        bool(prof and prof.location),
        bool(prof and prof.workplace_preferences),
        bool(prof and (prof.expected_pay_min or prof.expected_pay_max)),
        skills >= 3,
        skills >= 6,
        exps >= 1,
        edus >= 1,
        bool(prof and prof.links),
    ]
    return round(100 * sum(checks) / len(checks))
