"""Trust & safety triage: transparent priority scores for the moderation queue.

Collects open reports (grouped by what was reported) and listings waiting for review, then scores
each item from named signals with fixed weights. Every point of a score is traceable to a signal a
moderator can check. Nothing here changes any record: moderators decide.

Report details typed by reporters are never scored or shown here (they may contain anything);
only their reasons, counts and age are.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.safety import injection_signals
from app.core.security import utcnow
from app.models import (
    Job,
    JobStatus,
    Message,
    Organization,
    Project,
    ProjectStatus,
    Report,
    ReportStatus,
    ReportTarget,
    User,
)

REASON_WEIGHT = {
    "scam": 35,
    "harassment": 30,
    "discrimination": 30,
    "misleading": 15,
    "spam": 10,
    "other": 5,
}
REASON_LABEL = {
    "scam": "scam or fraud",
    "harassment": "harassment",
    "discrimination": "discrimination",
    "misleading": "misleading content",
    "spam": "spam",
    "other": "another reason",
}
FLAG_WEIGHT = {
    "payment_request": 40,
    "unrealistic_pay_claim": 30,
    "off_platform_contact": 25,
    "contact_details": 8,
    "wide_pay_range": 5,
    "missing_pay": 3,
    "short_description": 3,
    "shouting_title": 3,
}
BLOCKING = {"payment_request", "unrealistic_pay_claim", "off_platform_contact"}
CHECKS = {
    "payment_request": "Check whether people are asked to pay fees or use unusual payment methods.",
    "unrealistic_pay_claim": "Compare the pay claims with the work described.",
    "off_platform_contact": "Look for requests to move the conversation to outside chat apps.",
    "contact_details": "Check whether the contact details are a business address or personal data.",
    "reported": "Read the reports' reasons against the community guidelines.",
    "injection": "The text contains instructions aimed at automated tools; review it manually.",
    "new_organization": "The workspace is new: check its profile and other listings.",
    "org_reports": "The workspace has other open reports: review them together.",
}
_MODELS = {
    ReportTarget.JOB: Job,
    ReportTarget.PROJECT: Project,
    ReportTarget.USER: User,
    ReportTarget.ORGANIZATION: Organization,
    ReportTarget.MESSAGE: Message,
}


@dataclass
class Signal:
    code: str
    label: str
    weight: int
    detail: str


@dataclass
class TriageItem:
    kind: str  # job | project | user | organization | message
    id: uuid.UUID
    title: str
    source: str  # report | review | both
    waiting_since: datetime
    reports: int = 0
    reporters: int = 0
    reasons: list[str] = field(default_factory=list)
    organization_id: uuid.UUID | None = None
    signals: list[Signal] = field(default_factory=list)
    score: int = 0
    band: str = "low"
    checks: list[str] = field(default_factory=list)


def band_for(score: int) -> str:
    if score >= 60:
        return "urgent"
    if score >= 35:
        return "high"
    if score >= 15:
        return "normal"
    return "low"


def _hours(since: datetime, now: datetime) -> float:
    return (now - since).total_seconds() / 3600


async def collect(db: AsyncSession, limit: int = 40) -> list[TriageItem]:
    """Open reports grouped by target, plus listings pending review (merged when both)."""
    items: dict[tuple[str, uuid.UUID], TriageItem] = {}
    texts: dict[tuple[str, uuid.UUID], tuple[str, list]] = {}
    rows = (
        await db.execute(
            select(
                Report.target_type,
                Report.target_id,
                func.count(Report.id),
                func.count(func.distinct(Report.reporter_id)),
                func.array_agg(func.distinct(Report.reason)),
                func.min(Report.created_at),
            )
            .where(Report.status == ReportStatus.OPEN)
            .group_by(Report.target_type, Report.target_id)
            .limit(200)
        )
    ).all()
    for ttype, tid, n, reporters, reasons, oldest in rows:
        obj = await db.get(_MODELS[ttype], tid)
        if obj is None:
            continue
        title = next(
            (getattr(obj, a) for a in ("title", "name", "full_name") if hasattr(obj, a)),
            "A message",
        )
        key = (ttype.value, tid)
        items[key] = TriageItem(
            kind=ttype.value,
            id=tid,
            title=str(title)[:140],
            source="report",
            waiting_since=oldest,
            reports=n,
            reporters=reporters,
            reasons=sorted(r.value if hasattr(r, "value") else str(r) for r in reasons if r),
            organization_id=getattr(obj, "organization_id", None)
            or (obj.id if ttype == ReportTarget.ORGANIZATION else None),
        )
        if isinstance(obj, Job | Project):
            texts[key] = (f"{obj.title}\n{obj.description}", obj.quality_flags or [])
    for model, status, kind in (
        (Job, JobStatus.PENDING_REVIEW, "job"),
        (Project, ProjectStatus.PENDING_REVIEW, "project"),
    ):
        for obj in (await db.scalars(select(model).where(model.status == status).limit(100))).all():
            key = (kind, obj.id)
            texts[key] = (f"{obj.title}\n{obj.description}", obj.quality_flags or [])
            if key in items:
                items[key].source = "both"
                items[key].waiting_since = min(items[key].waiting_since, obj.updated_at)
            else:
                items[key] = TriageItem(
                    kind=kind,
                    id=obj.id,
                    title=obj.title[:140],
                    source="review",
                    waiting_since=obj.updated_at,
                    organization_id=obj.organization_id,
                )
    org_ids = {i.organization_id for i in items.values() if i.organization_id}
    orgs = (
        {
            o.id: o
            for o in (
                await db.scalars(select(Organization).where(Organization.id.in_(org_ids)))
            ).all()
        }
        if org_ids
        else {}
    )
    reported_orgs: dict[uuid.UUID, int] = {}
    for i in items.values():
        if i.reports and i.organization_id:
            reported_orgs[i.organization_id] = reported_orgs.get(i.organization_id, 0) + 1
    now = utcnow()
    for key, item in items.items():
        text, flags = texts.get(key, ("", []))
        score(
            item,
            text=text,
            flags=flags,
            org=orgs.get(item.organization_id),
            now=now,
            org_reported=reported_orgs.get(item.organization_id, 0),
        )
    ranked = sorted(items.values(), key=lambda i: (-i.score, i.waiting_since))
    return ranked[:limit]


def score(
    item: TriageItem,
    *,
    text: str,
    flags: list[dict],
    org: Organization | None,
    now: datetime,
    org_reported: int = 0,
) -> TriageItem:
    """Fill in signals, score, band and checks for one item (pure; used by the evaluations)."""
    sig: list[Signal] = []
    if item.reports:
        top = max(item.reasons, key=lambda r: REASON_WEIGHT.get(r, 0), default="other")
        reasons = ", ".join(REASON_LABEL.get(r, r) for r in item.reasons)
        sig.append(
            Signal(
                "reported",
                f"Reported for {REASON_LABEL.get(top, top)}",
                REASON_WEIGHT.get(top, 5),
                f"{item.reports} open report(s): {reasons}.",
            )
        )
        if item.reporters > 1:
            sig.append(
                Signal(
                    "many_reporters",
                    "Several people reported it",
                    min(30, 10 * (item.reporters - 1)),
                    f"{item.reporters} different people reported this.",
                )
            )
    for f in flags:
        code = f.get("code", "")
        if code in FLAG_WEIGHT:
            sig.append(
                Signal(code, f.get("message", code), FLAG_WEIGHT[code], "Automatic listing check.")
            )
    found = injection_signals(text) if text else []
    if found:
        sig.append(
            Signal(
                "injection",
                "Instructions aimed at automated tools",
                15,
                "Signals: " + ", ".join(found[:3]) + ".",
            )
        )
    if org is not None and org.created_at and now - org.created_at < timedelta(days=7):
        sig.append(Signal("new_organization", "New workspace", 10, "Created in the last 7 days."))
    if org_reported > (1 if item.reports else 0):
        sig.append(
            Signal(
                "org_reports",
                "Workspace has other reports",
                10,
                f"{org_reported} reported item(s) from this workspace.",
            )
        )
    hours = _hours(item.waiting_since, now)
    if hours > 48:
        sig.append(
            Signal("waiting", "Waiting over 2 days", 10, f"Waiting {int(hours // 24)} days.")
        )
    elif hours > 24:
        sig.append(Signal("waiting", "Waiting over a day", 5, f"Waiting {int(hours)} hours."))
    item.signals = sorted(sig, key=lambda s: -s.weight)
    item.score = min(100, sum(s.weight for s in sig))
    item.band = band_for(item.score)
    if item.band in ("normal", "low") and any(s.code in BLOCKING for s in item.signals):
        item.band = "high"  # a listing the automatic checks would block is never low priority
    item.checks = list(dict.fromkeys(CHECKS[s.code] for s in item.signals if s.code in CHECKS))[:3]
    return item
