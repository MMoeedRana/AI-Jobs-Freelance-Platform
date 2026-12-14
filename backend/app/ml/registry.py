"""Model registry: activation, safe artifact loading and the real-feedback training set."""

from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import uuid
from datetime import UTC, datetime

import joblib
import pandas as pd
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.model import ARTIFACT_FORMAT, JobFitModel
from app.models import ExternalJob, Job, ModelStatus, ModelVersion, RecommendationEvent
from app.services.audit import audit
from app.services.storage import get_storage

logger = logging.getLogger("nuvra.ml")

MODEL_NAME = "job-fit"
_CACHE: dict[str, JobFitModel] = {}
_LOCK = asyncio.Lock()

POSITIVE = {"apply", "save", "helpful"}
NEGATIVE = {"dismiss", "not_relevant"}
MIN_PAIRS = 300
MIN_PEOPLE = 30


class ArtifactError(Exception):
    pass


async def activate(db: AsyncSession, row: ModelVersion, *, actor_id: uuid.UUID | None) -> None:
    if row.status not in {ModelStatus.CANDIDATE, ModelStatus.RETIRED, ModelStatus.ACTIVE}:
        raise ValueError("Only trained versions can be activated.")
    previous = await db.scalar(
        select(ModelVersion.version).where(
            ModelVersion.name == row.name, ModelVersion.status == ModelStatus.ACTIVE
        )
    )
    await db.execute(
        update(ModelVersion)
        .where(
            ModelVersion.name == row.name,
            ModelVersion.status == ModelStatus.ACTIVE,
            ModelVersion.id != row.id,
        )
        .values(status=ModelStatus.RETIRED)
    )
    await db.flush()
    row.status = ModelStatus.ACTIVE
    row.activated_at = datetime.now(UTC)
    audit(
        db,
        "model.activated",
        actor_id=actor_id,
        target_type="model_version",
        target_id=str(row.id),
        version=row.version,
        previous=previous,
    )


async def load_artifact(row: ModelVersion) -> JobFitModel:
    """Fetch, verify (SHA-256) and unpickle. Only artifacts we wrote and hashed are loaded."""
    if row.version in _CACHE:
        return _CACHE[row.version]
    async with _LOCK:
        if row.version in _CACHE:
            return _CACHE[row.version]
        if not row.artifact_key or not row.artifact_sha256:
            raise ArtifactError("model version has no artifact")
        blob = await get_storage().get(row.artifact_key)
        if hashlib.sha256(blob).hexdigest() != row.artifact_sha256:
            raise ArtifactError("artifact checksum mismatch")
        payload = await asyncio.to_thread(joblib.load, io.BytesIO(blob))
        if payload.get("format") != ARTIFACT_FORMAT or not isinstance(
            payload.get("model"), JobFitModel
        ):
            raise ArtifactError("unsupported artifact format")
        _CACHE.clear()  # one serving version at a time keeps memory flat
        _CACHE[row.version] = payload["model"]
        return payload["model"]


async def active(db: AsyncSession) -> tuple[ModelVersion, JobFitModel] | None:
    row = await db.scalar(
        select(ModelVersion).where(
            ModelVersion.name == MODEL_NAME, ModelVersion.status == ModelStatus.ACTIVE
        )
    )
    if row is None:
        return None
    try:
        return row, await load_artifact(row)
    except Exception:
        # Serving falls back to transparent rules rather than failing the page.
        logger.exception("could not load active model", extra={"version": row.version})
        return None


async def platform_training_set(db: AsyncSession):
    """Real feedback → labelled pairs. Refuses until there is enough signal to learn from."""
    from app.ml.snapshots import candidate_snapshots, external_job_snapshots, job_snapshots
    from app.ml.train import InsufficientData, TrainingSet

    rows = (
        await db.execute(
            select(
                RecommendationEvent.user_id,
                RecommendationEvent.item_kind,
                RecommendationEvent.item_id,
                RecommendationEvent.action,
            )
            .where(RecommendationEvent.action.in_(POSITIVE | NEGATIVE))
            .order_by(RecommendationEvent.created_at)
        )
    ).all()
    latest: dict[tuple, int] = {}
    for user_id, kind, item_id, action in rows:
        latest[(user_id, kind, item_id)] = 1 if action in POSITIVE else 0
    people = {k[0] for k in latest}
    if len(latest) < MIN_PAIRS or len(people) < MIN_PEOPLE or len(set(latest.values())) < 2:
        raise InsufficientData(
            f"Not enough real feedback yet: {len(latest)} labelled pairs from {len(people)} "
            f"people (need {MIN_PAIRS} pairs from {MIN_PEOPLE} people, with both outcomes)."
        )
    cands = await candidate_snapshots(db, list(people))
    job_ids = [k[2] for k in latest if k[1] == "job"]
    ext_ids = [k[2] for k in latest if k[1] == "external_job"]
    jobs = await job_snapshots(
        db, list((await db.scalars(select(Job).where(Job.id.in_(job_ids)))).all())
    )
    jobs |= await external_job_snapshots(
        db, list((await db.scalars(select(ExternalJob).where(ExternalJob.id.in_(ext_ids)))).all())
    )
    records = [
        {
            "candidate": uid,
            "job": item,
            "label": label,
            "seniority": jobs[item].seniority or "unknown",
            "workplace": jobs[item].workplace,
        }
        for (uid, _kind, item), label in latest.items()
        if item in jobs
    ]
    frame = pd.DataFrame(records)
    return TrainingSet(
        kind="platform",
        candidates=cands,
        jobs=jobs,
        pairs=frame,
        provenance={
            "name": "platform-feedback",
            "version": datetime.now(UTC).strftime("%Y-%m-%d"),
            "kind": "platform",
            "candidates": len(people),
            "jobs": len(jobs),
            "pairs": len(frame),
            "positive_rate": round(float(frame["label"].mean()), 4),
            "notice": "Real on-platform feedback (applies, saves, dismissals).",
        },
    )
