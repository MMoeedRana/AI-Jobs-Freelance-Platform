"""Aggregated metrics for the analytics narrator: a hiring funnel for one workspace, and platform
totals for staff.

Only counts, shares and medians leave this module; never names, messages or other individual
records. Percentages are computed here, so a narrative can quote them without doing arithmetic
(the narrator rejects any number that is not one of these values).
"""

from __future__ import annotations

import statistics
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utcnow
from app.models import (
    Application,
    ApplicationStageEvent,
    ExternalJob,
    ExternalJobStatus,
    Job,
    JobSkill,
    JobStatus,
    Project,
    ProjectStatus,
    Proposal,
    Report,
    ReportStatus,
    Skill,
    User,
)

FUNNEL = ["applied", "in_review", "shortlisted", "interview", "offer", "hired"]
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


@dataclass
class Metric:
    key: str
    label: str
    value: float | int
    unit: str = "count"  # count | percent | days
    group: str = "summary"

    @property
    def text(self) -> str:
        v = self.value
        s = f"{v:,.0f}" if float(v).is_integer() else f"{v:,.1f}"
        return s + ("%" if self.unit == "percent" else "")


def pct(part: int, whole: int) -> int | None:
    return round(100 * part / whole) if whole else None


async def hiring_metrics(db: AsyncSession, org_id: uuid.UUID) -> list[Metric]:
    now = utcnow()
    d30, d60, d90 = now - timedelta(days=30), now - timedelta(days=60), now - timedelta(days=90)
    out: list[Metric] = []
    live = await db.scalar(
        select(func.count(Job.id)).where(
            Job.organization_id == org_id, Job.status == JobStatus.PUBLISHED
        )
    )
    out.append(Metric("live_jobs", "Live jobs", int(live or 0)))
    recent = await db.scalar(
        select(func.count(Application.id)).where(
            Application.organization_id == org_id, Application.created_at >= d30
        )
    )
    prior = await db.scalar(
        select(func.count(Application.id)).where(
            Application.organization_id == org_id,
            Application.created_at >= d60,
            Application.created_at < d30,
        )
    )
    out.append(Metric("applications_30d", "Applications, last 30 days", int(recent or 0)))
    out.append(Metric("applications_prev_30d", "Applications, the 30 days before", int(prior or 0)))
    stages = dict(
        (
            await db.execute(
                select(Application.stage, func.count(Application.id))
                .where(Application.organization_id == org_id, Application.created_at >= d90)
                .group_by(Application.stage)
            )
        ).all()
    )
    counts = {getattr(k, "value", k): int(v) for k, v in stages.items()}
    total = sum(counts.values())
    active = total - counts.get("withdrawn", 0)
    out.append(Metric("applications_90d", "Applications, last 90 days", total, group="funnel"))
    for st in [*FUNNEL, "rejected", "withdrawn"]:
        if counts.get(st):
            out.append(
                Metric(f"stage_{st}", f"Now at {STAGE_LABEL[st]}", counts[st], group="funnel")
            )
    waiting = counts.get("applied", 0)
    reviewed = pct(active - waiting, active)
    if reviewed is not None:
        out.append(
            Metric("reviewed_pct", "Applications reviewed (90 days)", reviewed, "percent", "funnel")
        )
    past_short = sum(counts.get(s, 0) for s in ("shortlisted", "interview", "offer", "hired"))
    sp = pct(past_short, active)
    if sp is not None:
        out.append(Metric("shortlist_pct", "Reached shortlist or later", sp, "percent", "funnel"))
    # Days from application to its first move by the team (applications from the last 90 days).
    firsts = (
        await db.execute(
            select(Application.created_at, func.min(ApplicationStageEvent.created_at))
            .join(ApplicationStageEvent, ApplicationStageEvent.application_id == Application.id)
            .where(
                Application.organization_id == org_id,
                Application.created_at >= d90,
                ApplicationStageEvent.from_stage == "applied",
                ApplicationStageEvent.to_stage != "withdrawn",
            )
            .group_by(Application.id, Application.created_at)
        )
    ).all()
    if firsts:
        days = [max(0.0, (moved - created).total_seconds() / 86400) for created, moved in firsts]
        out.append(
            Metric(
                "median_days_to_review",
                "Median days to first review",
                round(statistics.median(days), 1),
                "days",
                "speed",
            )
        )
    tops = (
        await db.execute(
            select(Job.title, func.count(Application.id))
            .join(Application, Application.job_id == Job.id)
            .where(Job.organization_id == org_id, Application.created_at >= d90)
            .group_by(Job.id, Job.title)
            .order_by(func.count(Application.id).desc())
            .limit(3)
        )
    ).all()
    for i, (title, n) in enumerate(tops, 1):
        out.append(Metric(f"top_job_{i}", f"Applicants: {title[:60]}", int(n), group="jobs"))
    proposals = await db.scalar(
        select(func.count(Proposal.id)).where(
            Proposal.organization_id == org_id, Proposal.created_at >= d30
        )
    )
    if proposals:
        out.append(Metric("proposals_30d", "Freelance proposals, last 30 days", int(proposals)))
    return out


async def platform_metrics(db: AsyncSession) -> list[Metric]:
    now = utcnow()
    d30, d60 = now - timedelta(days=30), now - timedelta(days=60)

    async def count(model, *where) -> int:
        return int(await db.scalar(select(func.count(model.id)).where(*where)) or 0)

    out = [
        Metric(
            "new_users_30d", "New accounts, last 30 days", await count(User, User.created_at >= d30)
        ),
        Metric(
            "new_users_prev_30d",
            "New accounts, the 30 days before",
            await count(User, User.created_at >= d60, User.created_at < d30),
        ),
        Metric(
            "live_jobs",
            "Live jobs",
            await count(
                Job,
                Job.status == JobStatus.PUBLISHED,
                (Job.closes_at.is_(None)) | (Job.closes_at > now),
            ),
            group="supply",
        ),
        Metric(
            "partner_listings",
            "Active partner listings",
            await count(ExternalJob, ExternalJob.status == ExternalJobStatus.ACTIVE),
            group="supply",
        ),
        Metric(
            "open_projects",
            "Open freelance projects",
            await count(Project, Project.status == ProjectStatus.OPEN),
            group="supply",
        ),
        Metric(
            "applications_30d",
            "Applications, last 30 days",
            await count(Application, Application.created_at >= d30),
            group="activity",
        ),
        Metric(
            "applications_prev_30d",
            "Applications, the 30 days before",
            await count(Application, Application.created_at >= d60, Application.created_at < d30),
            group="activity",
        ),
        Metric(
            "proposals_30d",
            "Proposals, last 30 days",
            await count(Proposal, Proposal.created_at >= d30),
            group="activity",
        ),
        Metric(
            "open_reports",
            "Open reports",
            await count(Report, Report.status == ReportStatus.OPEN),
            group="trust",
        ),
        Metric(
            "pending_review",
            "Listings waiting for review",
            await count(Job, Job.status == JobStatus.PENDING_REVIEW)
            + await count(Project, Project.status == ProjectStatus.PENDING_REVIEW),
            group="trust",
        ),
    ]
    skills = (
        await db.execute(
            select(Skill.name, func.count(JobSkill.job_id))
            .join(JobSkill, JobSkill.skill_id == Skill.id)
            .join(Job, Job.id == JobSkill.job_id)
            .where(Job.status == JobStatus.PUBLISHED)
            .group_by(Skill.name)
            .order_by(func.count(JobSkill.job_id).desc(), Skill.name)
            .limit(5)
        )
    ).all()
    for i, (name, n) in enumerate(skills, 1):
        out.append(Metric(f"top_skill_{i}", f"Live jobs asking for {name}", int(n), group="skills"))
    return out
