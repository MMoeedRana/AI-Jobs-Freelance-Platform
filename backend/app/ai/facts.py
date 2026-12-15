"""Verified facts and evidence that agents may rely on.

"Verified" means the person put it on their profile themselves (CV fields reach the profile only
after the person accepts them). Agents may only make claims about a candidate that map to one of
these facts; the copilot's verifier checks every claim against them.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Education,
    Experience,
    Job,
    JobSkill,
    Organization,
    ParsedResumeSection,
    ProfileSkill,
    Skill,
    TalentProfile,
)

LEVELS = {1: "beginner", 2: "basic", 3: "working", 4: "strong", 5: "expert"}


@dataclass
class Fact:
    id: str
    kind: str  # headline | summary | years | skill | experience | education | location | workplace
    text: str
    source: str = "profile"
    skill_slug: str | None = None


@dataclass
class JobBrief:
    id: uuid.UUID
    organization_id: uuid.UUID
    title: str
    organization: str
    description: str
    seniority: str | None
    workplace: str
    location: str | None
    employment_type: str | None
    required: list[tuple[str, str]] = field(default_factory=list)  # (slug, name)
    nice: list[tuple[str, str]] = field(default_factory=list)


def _period(start, end) -> str:
    s = start.strftime("%b %Y") if start else "?"
    e = end.strftime("%b %Y") if end else "present"
    return f"{s} – {e}"


async def profile_facts(db: AsyncSession, user_id: uuid.UUID, prefix: str = "F") -> list[Fact]:
    facts: list[Fact] = []

    def add(kind: str, text: str, source: str = "profile", slug: str | None = None) -> None:
        facts.append(Fact(f"{prefix}{len(facts) + 1}", kind, text.strip()[:400], source, slug))

    prof = await db.get(TalentProfile, user_id)
    if prof:
        if prof.headline:
            add("headline", f"Headline: {prof.headline}")
        if prof.years_experience is not None:
            add("years", f"{prof.years_experience} years of professional experience")
        if prof.summary:
            add("summary", f"Summary: {prof.summary[:400]}")
        if prof.location:
            add("location", f"Based in {prof.location}")
        if prof.workplace_preferences:
            add("workplace", "Prefers " + ", ".join(prof.workplace_preferences) + " work")
    rows = await db.execute(
        select(Skill.name, Skill.slug, ProfileSkill.level)
        .join(Skill, Skill.id == ProfileSkill.skill_id)
        .where(ProfileSkill.user_id == user_id)
        .order_by(ProfileSkill.level.desc(), Skill.name)
    )
    for name, slug, level in rows.all():
        add("skill", f"Skill: {name} ({LEVELS.get(level, 'working')} level)", slug=slug)
    for e in (
        await db.scalars(
            select(Experience)
            .where(Experience.user_id == user_id)
            .order_by(Experience.start_date.desc())
            .limit(8)
        )
    ).all():
        desc = f": {e.description[:220]}" if e.description else ""
        add("experience", f"{e.title} at {e.company} ({_period(e.start_date, e.end_date)}){desc}")
    for ed in (
        await db.scalars(select(Education).where(Education.user_id == user_id).limit(5))
    ).all():
        years = f" ({ed.start_year or '?'}–{ed.end_year or 'present'})" if ed.end_year else ""
        add(
            "education",
            f"{ed.degree}{' in ' + ed.field if ed.field else ''}, {ed.institution}{years}",
        )
    return facts


async def cv_evidence(
    db: AsyncSession, document_id: uuid.UUID | None, terms: list[str], start: int, prefix: str = "E"
) -> list[Fact]:
    """Short CV lines that mention a required skill (from the CV sent with the application)."""
    if not document_id or not terms:
        return []
    sections = (
        await db.scalars(
            select(ParsedResumeSection)
            .where(ParsedResumeSection.document_id == document_id)
            .order_by(ParsedResumeSection.position)
        )
    ).all()
    out: list[Fact] = []
    patterns = [(t, re.compile(rf"(?<![a-z0-9]){re.escape(t.lower())}(?![a-z0-9])")) for t in terms]
    for s in sections:
        for line in s.content.splitlines():
            low = line.lower().strip()
            if len(low) < 8:
                continue
            hits = [t for t, p in patterns if p.search(low)]
            if hits:
                out.append(
                    Fact(
                        f"{prefix}{start + len(out)}",
                        "cv_line",
                        line.strip()[:240],
                        source=f"CV › {(s.heading or s.kind).title()}",
                    )
                )
            if len(out) >= 8:
                return out
    return out


async def job_brief(db: AsyncSession, job: Job) -> JobBrief:
    org = await db.get(Organization, job.organization_id)
    rows = await db.execute(
        select(Skill.slug, Skill.name, JobSkill.required)
        .join(Skill, Skill.id == JobSkill.skill_id)
        .where(JobSkill.job_id == job.id)
        .order_by(Skill.name)
    )
    brief = JobBrief(
        id=job.id,
        organization_id=job.organization_id,
        title=job.title,
        organization=org.name if org else "",
        description=job.description or "",
        seniority=job.seniority.value if job.seniority else None,
        workplace=job.workplace.value,
        location=job.location,
        employment_type=job.employment_type.value if job.employment_type else None,
    )
    for slug, name, required in rows.all():
        (brief.required if required else brief.nice).append((slug, name))
    return brief


def facts_block(facts: list[Fact]) -> str:
    return "\n".join(f"[{f.id}] {f.text}" for f in facts) or "(no verified facts)"
