"""Staff: ingestion sources and runs, the model registry, and real data insights.

Moderators can read everything here; approving sources, starting runs, training and activating
models are admin-only. Non-staff get 404 (the area doesn't exist for them).
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

import pandas as pd
from fastapi import APIRouter, BackgroundTasks, Query
from sqlalchemy import func, select

from app.api.deps import DB, Ctx, CurrentPrincipal
from app.core.config import get_settings
from app.core.errors import AppError, NotFound, PermissionDenied
from app.ingestion.catalog import sync_catalog
from app.ingestion.runner import create_run, execute_run, has_open_run
from app.ml import registry
from app.models import (
    ExternalJob,
    ExternalJobSkill,
    ExternalJobStatus,
    IngestionRun,
    IngestionSource,
    Job,
    JobSkill,
    JobStatus,
    ModelStatus,
    ModelVersion,
    PlatformRole,
    RecommendationEvent,
    Skill,
    SourceStatus,
    User,
)
from app.schemas.data import (
    ApproveIn,
    CountRow,
    Insights,
    ModelVersionDetail,
    ModelVersionOut,
    PauseIn,
    PayRow,
    RunOut,
    SourceOut,
    TrainIn,
)
from app.services.access import require_staff
from app.services.audit import audit

logger = logging.getLogger("nuvra.data")
router = APIRouter(tags=["data & ml admin"])

MANUAL_RUN_GAP_MINUTES = 5


def _require_admin(user: User) -> None:
    require_staff(user)
    if user.platform_role != PlatformRole.ADMIN:
        raise PermissionDenied("Only platform admins can do this.")


def _run_out(run: IngestionRun, key: str | None = None, events: bool = False) -> RunOut:
    out = RunOut.model_validate(run)
    out.source_key = key
    if not events:
        out.events = []
    return out


# ── Ingestion ──────────────────────────────────────────────────────────────────


async def _source_out(db, s: IngestionSource) -> SourceOut:
    counts = dict(
        (
            await db.execute(
                select(ExternalJob.status, func.count())
                .where(ExternalJob.source_id == s.id)
                .group_by(ExternalJob.status)
            )
        ).all()
    )
    last = await db.scalar(
        select(IngestionRun)
        .where(IngestionRun.source_id == s.id)
        .order_by(IngestionRun.created_at.desc())
        .limit(1)
    )
    next_run = None
    if s.status == SourceStatus.APPROVED:
        anchor = s.last_success_at or s.last_run_at
        next_run = anchor + timedelta(minutes=s.min_interval_minutes) if anchor else None
    return SourceOut(
        id=s.id,
        key=s.key,
        name=s.name,
        connector=s.connector,
        homepage_url=s.homepage_url,
        terms_url=s.terms_url,
        terms_summary=s.terms_summary,
        attribution=s.attribution,
        is_demo=s.is_demo,
        status=s.status.value,
        status_reason=s.status_reason,
        approved_at=s.approved_at,
        min_interval_minutes=s.min_interval_minutes,
        max_items_per_run=s.max_items_per_run,
        request_delay_ms=s.request_delay_ms,
        last_run_at=s.last_run_at,
        last_success_at=s.last_success_at,
        next_run_at=next_run,
        active_jobs=int(counts.get(ExternalJobStatus.ACTIVE, 0)),
        total_jobs=int(sum(counts.values())),
        last_run=_run_out(last, s.key) if last else None,
    )


async def _source(db, source_id: uuid.UUID) -> IngestionSource:
    s = await db.get(IngestionSource, source_id)
    if s is None:
        raise NotFound("Source not found.")
    return s


@router.get("/admin/ingestion/sources", response_model=list[SourceOut], summary="Ingestion sources")
async def list_sources(principal: CurrentPrincipal, db: DB) -> list[SourceOut]:
    require_staff(principal.user)
    if await sync_catalog(db):
        await db.commit()
    rows = (await db.scalars(select(IngestionSource).order_by(IngestionSource.name))).all()
    return [await _source_out(db, s) for s in rows]


@router.post(
    "/admin/ingestion/sources/{source_id}/approve",
    response_model=SourceOut,
    summary="Approve a source after reviewing its terms",
)
async def approve_source(
    source_id: uuid.UUID, data: ApproveIn, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> SourceOut:
    _require_admin(principal.user)
    if not data.terms_reviewed:
        raise AppError(
            "Confirm that you've read the source's current terms and they allow this use.",
            code="terms_not_reviewed",
            status_code=422,
        )
    s = await _source(db, source_id)
    s.status = SourceStatus.APPROVED
    s.status_reason = data.note
    s.approved_by_id = principal.user.id
    s.approved_at = datetime.now(UTC)
    audit(
        db,
        "ingestion.source_approved",
        actor_id=principal.user.id,
        target_type="ingestion_source",
        target_id=str(s.id),
        ip=ctx.ip,
        key=s.key,
        terms_url=s.terms_url,
        note=data.note,
    )
    await db.commit()
    return await _source_out(db, s)


@router.post(
    "/admin/ingestion/sources/{source_id}/pause", response_model=SourceOut, summary="Pause a source"
)
async def pause_source(
    source_id: uuid.UUID, data: PauseIn, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> SourceOut:
    _require_admin(principal.user)
    s = await _source(db, source_id)
    s.status = SourceStatus.PAUSED
    s.status_reason = data.reason
    audit(
        db,
        "ingestion.source_paused",
        actor_id=principal.user.id,
        target_type="ingestion_source",
        target_id=str(s.id),
        ip=ctx.ip,
        key=s.key,
        reason=data.reason,
    )
    await db.commit()
    return await _source_out(db, s)


async def _execute_inline(run_id: uuid.UUID) -> None:
    from app.db.session import standalone_session

    async with standalone_session() as db:
        await execute_run(db, run_id)


@router.post(
    "/admin/ingestion/sources/{source_id}/run",
    response_model=RunOut,
    status_code=202,
    summary="Start a run now",
)
async def run_source(
    source_id: uuid.UUID,
    principal: CurrentPrincipal,
    db: DB,
    ctx: Ctx,
    background: BackgroundTasks,
) -> RunOut:
    _require_admin(principal.user)
    s = await _source(db, source_id)
    if s.status != SourceStatus.APPROVED:
        raise AppError(
            "Approve this source after reviewing its terms before running it.",
            code="source_not_approved",
            status_code=409,
        )
    if await has_open_run(db, s.id):
        raise AppError("A run is already in progress.", code="run_in_progress", status_code=409)
    gap = min(MANUAL_RUN_GAP_MINUTES, s.min_interval_minutes)
    if s.last_run_at and datetime.now(UTC) < s.last_run_at + timedelta(minutes=gap):
        raise AppError(
            f"Wait {gap} minutes between runs to stay polite to the source.",
            code="too_soon",
            status_code=409,
        )
    run = await create_run(db, s, trigger="manual", actor_id=principal.user.id)
    audit(
        db,
        "ingestion.run_requested",
        actor_id=principal.user.id,
        target_type="ingestion_source",
        target_id=str(s.id),
        ip=ctx.ip,
        run_id=str(run.id),
    )
    await db.commit()
    if get_settings().task_dispatch == "inline":
        background.add_task(_execute_inline, run.id)
    else:
        try:
            from app.worker.tasks import run_ingestion

            run_ingestion.delay(str(run.id))
        except Exception:  # noqa: BLE001 - broker down: run in-process instead
            logger.warning("ingestion_queue_unavailable", extra={"run_id": str(run.id)})
            background.add_task(_execute_inline, run.id)
    return _run_out(run, s.key)


@router.get("/admin/ingestion/runs", response_model=list[RunOut], summary="Recent runs")
async def list_runs(
    principal: CurrentPrincipal,
    db: DB,
    source_id: uuid.UUID | None = None,
    limit: int = Query(default=30, ge=1, le=100),
) -> list[RunOut]:
    require_staff(principal.user)
    stmt = (
        select(IngestionRun, IngestionSource.key)
        .join(IngestionSource, IngestionSource.id == IngestionRun.source_id)
        .order_by(IngestionRun.created_at.desc())
        .limit(limit)
    )
    if source_id:
        stmt = stmt.where(IngestionRun.source_id == source_id)
    return [_run_out(run, key) for run, key in (await db.execute(stmt)).all()]


@router.get("/admin/ingestion/runs/{run_id}", response_model=RunOut, summary="Run detail")
async def run_detail(run_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> RunOut:
    require_staff(principal.user)
    row = (
        await db.execute(
            select(IngestionRun, IngestionSource.key)
            .join(IngestionSource, IngestionSource.id == IngestionRun.source_id)
            .where(IngestionRun.id == run_id)
        )
    ).first()
    if row is None:
        raise NotFound("Run not found.")
    return _run_out(row[0], row[1], events=True)


# ── Model registry ─────────────────────────────────────────────────────────────


def _headline(m: ModelVersion) -> dict:
    t = (m.metrics or {}).get("test") or {}
    return {
        k: t[k] for k in ("roc_auc", "average_precision", "ndcg_at_5", "precision_at_5") if k in t
    }


def _version_out(m: ModelVersion) -> ModelVersionOut:
    out = ModelVersionOut.model_validate(m)
    out.headline = _headline(m)
    return out


@router.get("/admin/ml/models", response_model=list[ModelVersionOut], summary="Model versions")
async def list_models(principal: CurrentPrincipal, db: DB) -> list[ModelVersionOut]:
    require_staff(principal.user)
    rows = (
        await db.scalars(select(ModelVersion).order_by(ModelVersion.created_at.desc()).limit(50))
    ).all()
    return [_version_out(m) for m in rows]


@router.get(
    "/admin/ml/models/{model_id}", response_model=ModelVersionDetail, summary="Model card & metrics"
)
async def model_detail(
    model_id: uuid.UUID, principal: CurrentPrincipal, db: DB
) -> ModelVersionDetail:
    require_staff(principal.user)
    m = await db.get(ModelVersion, model_id)
    if m is None:
        raise NotFound("Model version not found.")
    out = ModelVersionDetail.model_validate(m)
    out.headline = _headline(m)
    return out


async def _train_inline(version_id: uuid.UUID, source: str) -> None:
    from app.ml.train import InsufficientData, train_and_register

    try:
        await train_and_register(source=source, version_id=version_id)
    except InsufficientData:
        pass  # recorded on the version row
    except Exception:  # noqa: BLE001 - recorded on the version row
        logger.warning("inline training failed", extra={"version_id": str(version_id)})


@router.post(
    "/admin/ml/models/train",
    response_model=ModelVersionOut,
    status_code=202,
    summary="Train a new job-fit version",
)
async def train_model(
    data: TrainIn, principal: CurrentPrincipal, db: DB, ctx: Ctx, background: BackgroundTasks
) -> ModelVersionOut:
    _require_admin(principal.user)
    busy = await db.scalar(
        select(func.count())
        .select_from(ModelVersion)
        .where(
            ModelVersion.status == ModelStatus.TRAINING,
            ModelVersion.created_at > datetime.now(UTC) - timedelta(minutes=30),
        )
    )
    if busy:
        raise AppError(
            "A training job is already running.", code="training_in_progress", status_code=409
        )
    row = ModelVersion(
        name=registry.MODEL_NAME,
        version=f"{registry.MODEL_NAME}-pending-{uuid.uuid4().hex[:12]}",
        status=ModelStatus.TRAINING,
        dataset_kind=data.source,
        trained_by_id=principal.user.id,
    )
    db.add(row)
    await db.flush()
    audit(
        db,
        "model.training_requested",
        actor_id=principal.user.id,
        target_type="model_version",
        target_id=str(row.id),
        ip=ctx.ip,
        source=data.source,
    )
    await db.commit()
    if get_settings().task_dispatch == "inline":
        background.add_task(_train_inline, row.id, data.source)
    else:
        try:
            from app.worker.tasks import train_job_fit

            train_job_fit.delay(str(row.id), data.source)
        except Exception:  # noqa: BLE001
            background.add_task(_train_inline, row.id, data.source)
    return _version_out(row)


@router.post(
    "/admin/ml/models/{model_id}/activate",
    response_model=ModelVersionOut,
    summary="Serve this version",
)
async def activate_model(
    model_id: uuid.UUID, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> ModelVersionOut:
    _require_admin(principal.user)
    m = await db.get(ModelVersion, model_id)
    if m is None:
        raise NotFound("Model version not found.")
    if m.status not in {ModelStatus.CANDIDATE, ModelStatus.RETIRED}:
        raise AppError(
            "Only a trained, inactive version can be activated.",
            code="invalid_transition",
            status_code=409,
        )
    try:
        await registry.load_artifact(m)  # verify before serving
    except Exception as exc:
        raise AppError(
            "This version's artifact could not be verified, so it can't be served.",
            code="artifact_invalid",
            status_code=409,
        ) from exc
    await registry.activate(db, m, actor_id=principal.user.id)
    await db.commit()
    return _version_out(m)


# ── Insights: real aggregates over current listings ────────────────────────────

_MONTHLY = {"hour": 160.0, "month": 1.0, "year": 1 / 12}


@router.get("/admin/insights", response_model=Insights, summary="Live data insights")
async def insights(principal: CurrentPrincipal, db: DB) -> Insights:
    require_staff(principal.user)
    now = datetime.now(UTC)
    live_job = (Job.status == JobStatus.PUBLISHED) & (
        (Job.closes_at.is_(None)) | (Job.closes_at > now)
    )
    live_ext = ExternalJob.status == ExternalJobStatus.ACTIVE

    platform = (
        await db.execute(
            select(
                Job.workplace,
                Job.seniority,
                Job.salary_min,
                Job.salary_max,
                Job.currency,
                Job.pay_period,
                Job.published_at,
                Job.is_demo,
            ).where(live_job)
        )
    ).all()
    external = (
        await db.execute(
            select(
                ExternalJob.workplace,
                ExternalJob.seniority,
                ExternalJob.salary_min,
                ExternalJob.salary_max,
                ExternalJob.currency,
                ExternalJob.pay_period,
                ExternalJob.first_seen_at,
                ExternalJob.is_demo,
            ).where(live_ext)
        )
    ).all()
    cols = ["workplace", "seniority", "lo", "hi", "currency", "period", "seen", "demo"]
    frame = pd.DataFrame([tuple(r) for r in (*platform, *external)], columns=cols)

    def counts(series: pd.Series) -> list[CountRow]:
        vc = series.dropna().map(lambda v: getattr(v, "value", v)).value_counts()
        return [CountRow(label=str(k), value=int(v)) for k, v in vc.items()]

    skill_rows = (
        await db.execute(
            select(Skill.name, func.count())
            .select_from(JobSkill)
            .join(Skill, Skill.id == JobSkill.skill_id)
            .join(Job, Job.id == JobSkill.job_id)
            .where(live_job)
            .group_by(Skill.name)
        )
    ).all()
    ext_skill_rows = (
        await db.execute(
            select(Skill.name, func.count())
            .select_from(ExternalJobSkill)
            .join(Skill, Skill.id == ExternalJobSkill.skill_id)
            .join(ExternalJob, ExternalJob.id == ExternalJobSkill.external_job_id)
            .where(live_ext)
            .group_by(Skill.name)
        )
    ).all()
    skills = pd.Series(dict(skill_rows), dtype="int64").add(
        pd.Series(dict(ext_skill_rows), dtype="int64"), fill_value=0
    )
    top = skills.sort_values(ascending=False).head(15)

    pay: list[PayRow] = []
    weekly: list[CountRow] = []
    if not frame.empty:
        usd = frame[(frame["currency"] == "USD") & frame["period"].notna()].copy()
        if not usd.empty:
            usd["mid"] = usd[["lo", "hi"]].astype(float).mean(axis=1, skipna=True)
            usd["per_month"] = usd.apply(
                lambda r: r["mid"] * _MONTHLY[getattr(r["period"], "value", r["period"])], axis=1
            )
            usd["level"] = usd["seniority"].map(lambda v: getattr(v, "value", v) or "unknown")
            for level, g in usd.dropna(subset=["per_month"]).groupby("level"):
                pay.append(
                    PayRow(
                        seniority=str(level),
                        median=round(float(g["per_month"].median()), 2),
                        n=len(g),
                    )
                )
        seen = pd.to_datetime(frame["seen"], utc=True).dropna()
        recent = seen[seen > pd.Timestamp(now - timedelta(weeks=8))]
        # Week starting Monday (UTC), as an ISO date label.
        week_start = (
            recent.dt.normalize() - pd.to_timedelta(recent.dt.day_of_week, unit="D")
        ).dt.date
        by_week = week_start.value_counts().sort_index()
        weekly = [CountRow(label=str(d), value=int(v)) for d, v in by_week.items()]

    feedback = (
        await db.execute(
            select(RecommendationEvent.action, func.count())
            .where(RecommendationEvent.created_at > now - timedelta(days=30))
            .group_by(RecommendationEvent.action)
        )
    ).all()
    demo = int(frame["demo"].sum()) if not frame.empty else 0
    notes = ["Counts are live listings right now (published platform jobs + active external jobs)."]
    if demo:
        notes.append(f"{demo} of these listings are labelled demo data.")
    notes.append("Pay medians use USD listings only, converted to a monthly figure (160 h/month).")
    return Insights(
        generated_at=now,
        listings={"platform": len(platform), "external": len(external), "demo": demo},
        top_skills=[CountRow(label=str(k), value=int(v)) for k, v in top.items()],
        workplace=counts(frame["workplace"]) if not frame.empty else [],
        seniority=counts(frame["seniority"]) if not frame.empty else [],
        weekly_new=weekly,
        pay_usd_month=sorted(pay, key=lambda r: r.median),
        recommendation_feedback=[CountRow(label=a, value=int(n)) for a, n in feedback],
        notes=notes,
    )
