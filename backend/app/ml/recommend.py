"""Job recommendations for a candidate, with explanations.

Scoring uses the active job-fit model. If no model is active (or it can't be loaded) the service
falls back to transparent rules and says so: recommendations never depend on ML being available.
"""

from __future__ import annotations

import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import numpy as np
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml import registry
from app.ml.features import (
    FEATURE_BY_KEY,
    CandidateSnapshot,
    JobSnapshot,
    location_fit,
    skill_overlap,
    workplace_fit,
)
from app.ml.model import band
from app.ml.snapshots import candidate_snapshots, external_job_snapshots, job_snapshots
from app.models import (
    Application,
    ExternalJob,
    ExternalJobStatus,
    Job,
    JobStatus,
    OrganizationMember,
    RecommendationEvent,
)

POOL_SIZE = 300
PER_COMPANY = 2
NEGATIVE_ACTIONS = ("dismiss", "not_relevant")
SYNTHETIC_NOTICE = (
    "Suggestions come from a model trained on synthetic demo data. Treat them as a starting point, "
    "not a verdict — every job is still listed in search."
)
FALLBACK_NOTICE = "Suggestions use simple skill-matching rules while no trained model is active."
PLATFORM_NOTICE = "Suggestions come from a model trained on feedback from people on this platform."

# Transparent fallback weights (sum to 1).
_RULES = {"required_coverage": 0.7, "nice_coverage": 0.1, "workplace_fit": 0.1, "location_fit": 0.1}


@dataclass
class Reason:
    key: str
    label: str
    text: str
    impact: str  # up | down
    contribution: float


@dataclass
class Fit:
    score: float
    band: str
    band_label: str
    reasons: list[Reason]
    matched: list[str]
    missing: list[str]
    nice_matched: list[str]
    version: str | None
    dataset_kind: str | None
    fallback: bool


@dataclass
class Recommendation:
    kind: str  # job | external_job
    item: Job | ExternalJob
    fit: Fit


@dataclass
class ModelInfo:
    version: str | None
    dataset_kind: str | None
    fallback: bool
    notice: str
    trained_at: datetime | None = None


@dataclass
class Scored:
    items: list[Recommendation] = field(default_factory=list)
    model: ModelInfo | None = None
    profile_ready: bool = True


def _skills(c: CandidateSnapshot, j: JobSnapshot) -> tuple[list[str], list[str], list[str]]:
    name = j.skill_names.get
    matched = [name(s, s) for s in j.required if s in c.skills]
    missing = [name(s, s) for s in j.required if s not in c.skills]
    nice = [name(s, s) for s in j.nice if s in c.skills]
    return matched, missing, nice


def _rule_scores(pairs: list[tuple[CandidateSnapshot, JobSnapshot]]) -> list[tuple[float, list]]:
    out = []
    for c, j in pairs:
        f = skill_overlap(c, j) | {
            "workplace_fit": workplace_fit(c.workplaces, j.workplace),
            "location_fit": location_fit(c.location, j.workplace, j.location),
        }
        score = sum(w * f[k] for k, w in _RULES.items())
        reasons = []
        for key, weight in _RULES.items():
            centred = weight * (f[key] - 0.5)
            if abs(centred) >= 0.02:
                feat = FEATURE_BY_KEY[key]
                reasons.append(
                    Reason(
                        key,
                        feat.label,
                        feat.up if centred > 0 else feat.down,
                        "up" if centred > 0 else "down",
                        round(centred, 3),
                    )
                )
        reasons.sort(key=lambda r: abs(r.contribution), reverse=True)
        out.append((round(float(score), 3), reasons[:4]))
    return out


async def model_info(db: AsyncSession) -> tuple[ModelInfo, object | None]:
    loaded = await registry.active(db)
    if loaded is None:
        return ModelInfo(None, None, True, FALLBACK_NOTICE), None
    row, model = loaded
    notice = SYNTHETIC_NOTICE if row.dataset_kind == "synthetic" else PLATFORM_NOTICE
    return ModelInfo(row.version, row.dataset_kind, False, notice, row.trained_at), model


async def score_pairs(
    db: AsyncSession, candidate: CandidateSnapshot, jobs: list[JobSnapshot]
) -> tuple[list[Fit], ModelInfo]:
    info, model = await model_info(db)
    pairs = [(candidate, j) for j in jobs]
    fits: list[Fit] = []
    if model is not None:
        X = model.features(pairs)
        probs = model.predict(X)
        for (c, j), x, p in zip(pairs, X, probs, strict=True):
            reasons = [
                Reason(
                    r.key,
                    r.label,
                    r.text,
                    "up" if r.contribution >= 0 else "down",
                    r.contribution,
                )
                for r in model.explain(x)
            ]
            fits.append(_fit(c, j, float(p), reasons, info))
    else:
        for (c, j), (score, reasons) in zip(pairs, _rule_scores(pairs), strict=True):
            fits.append(_fit(c, j, score, reasons, info))
    return fits, info


def _fit(
    c: CandidateSnapshot, j: JobSnapshot, p: float, reasons: list[Reason], info: ModelInfo
) -> Fit:
    matched, missing, nice = _skills(c, j)
    key, label = band(p)
    return Fit(
        score=round(p, 3),
        band=key,
        band_label=label,
        reasons=reasons,
        matched=matched,
        missing=missing,
        nice_matched=nice,
        version=info.version,
        dataset_kind=info.dataset_kind,
        fallback=info.fallback,
    )


async def _excluded(db: AsyncSession, user_id: uuid.UUID) -> tuple[set, set, set]:
    applied = set(
        await db.scalars(select(Application.job_id).where(Application.applicant_id == user_id))
    )
    orgs = set(
        await db.scalars(
            select(OrganizationMember.organization_id).where(OrganizationMember.user_id == user_id)
        )
    )
    since = datetime.now(UTC) - timedelta(days=90)
    dismissed = set(
        (
            await db.execute(
                select(RecommendationEvent.item_kind, RecommendationEvent.item_id).where(
                    RecommendationEvent.user_id == user_id,
                    RecommendationEvent.action.in_(NEGATIVE_ACTIONS),
                    RecommendationEvent.created_at > since,
                )
            )
        ).all()
    )
    return applied, orgs, dismissed


async def recommend(db: AsyncSession, user_id: uuid.UUID, limit: int = 10) -> Scored:
    candidate = (await candidate_snapshots(db, [user_id]))[user_id]
    if not candidate.skills:
        info, _ = await model_info(db)
        return Scored(items=[], model=info, profile_ready=False)

    applied, orgs, dismissed = await _excluded(db, user_id)
    now = datetime.now(UTC)
    conditions = [
        Job.status == JobStatus.PUBLISHED,
        or_(Job.closes_at.is_(None), Job.closes_at > now),
    ]
    if orgs:
        conditions.append(Job.organization_id.not_in(orgs))
    if applied:
        conditions.append(Job.id.not_in(applied))
    jobs = (
        await db.scalars(
            select(Job).where(*conditions).order_by(Job.published_at.desc()).limit(POOL_SIZE)
        )
    ).all()
    externals = (
        await db.scalars(
            select(ExternalJob)
            .where(ExternalJob.status == ExternalJobStatus.ACTIVE)
            .order_by(ExternalJob.posted_at.desc().nulls_last())
            .limit(POOL_SIZE)
        )
    ).all()
    jobs = [j for j in jobs if ("job", j.id) not in dismissed]
    externals = [e for e in externals if ("external_job", e.id) not in dismissed]

    snaps = await job_snapshots(db, jobs)
    snaps_ext = await external_job_snapshots(db, externals)
    entries: list[tuple[str, Job | ExternalJob, JobSnapshot]] = [
        ("job", j, snaps[j.id]) for j in jobs
    ] + [("external_job", e, snaps_ext[e.id]) for e in externals]
    # Listings without any tagged skill can't be matched meaningfully.
    entries = [e for e in entries if e[2].required]
    if not entries:
        info, _ = await model_info(db)
        return Scored(items=[], model=info)

    fits, info = await score_pairs(db, candidate, [e[2] for e in entries])
    order = np.argsort([-f.score for f in fits], kind="stable")
    per_company: Counter = Counter()
    out: list[Recommendation] = []
    for i in order:
        kind, item, _snap = entries[i]
        fit = fits[i]
        if not fit.matched:
            continue  # never suggest a job that shares no required skill
        company = item.organization_id if kind == "job" else item.company_key
        if per_company[company] >= PER_COMPANY:
            continue
        per_company[company] += 1
        out.append(Recommendation(kind, item, fit))
        if len(out) >= limit:
            break
    return Scored(items=out, model=info)


async def fit_for(
    db: AsyncSession, user_id: uuid.UUID, item: Job | ExternalJob
) -> tuple[Fit | None, ModelInfo]:
    candidate = (await candidate_snapshots(db, [user_id]))[user_id]
    if isinstance(item, Job):
        snap = (await job_snapshots(db, [item]))[item.id]
    else:
        snap = (await external_job_snapshots(db, [item]))[item.id]
    if not candidate.skills or not snap.required:
        info, _ = await model_info(db)
        return None, info
    fits, info = await score_pairs(db, candidate, [snap])
    return fits[0], info


async def log_events(
    db: AsyncSession,
    user_id: uuid.UUID,
    events: list[tuple[str, uuid.UUID, str, float | None, int | None]],
    *,
    version: str | None,
    fallback: bool,
    dedupe_hours: int = 0,
) -> None:
    """Record (kind, id, action, score, rank) events. Impressions are de-duplicated per hour."""
    if dedupe_hours and events:
        since = datetime.now(UTC) - timedelta(hours=dedupe_hours)
        seen = set(
            (
                await db.execute(
                    select(RecommendationEvent.item_kind, RecommendationEvent.item_id).where(
                        RecommendationEvent.user_id == user_id,
                        RecommendationEvent.action == events[0][2],
                        RecommendationEvent.created_at > since,
                    )
                )
            ).all()
        )
        events = [e for e in events if (e[0], e[1]) not in seen]
    for kind, item_id, action, score, rank in events:
        db.add(
            RecommendationEvent(
                user_id=user_id,
                item_kind=kind,
                item_id=item_id,
                action=action,
                score=score,
                rank=rank,
                model_version=version,
                is_fallback=fallback,
            )
        )
