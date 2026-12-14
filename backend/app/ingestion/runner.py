"""Run one ingestion: compliance gate → fetch → normalise → quality gate → upsert → de-duplicate →
expire → record counts. Raw payloads are never stored or logged."""

from __future__ import annotations

import logging
import re
import time
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher

import httpx
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.documents.parser import SkillMatcher, SkillTerm
from app.ingestion.connectors import CONNECTORS
from app.ingestion.http import FetchError, PoliteClient, SourceBlocked
from app.ingestion.normalize import InvalidItem, NormalizedJob, company_key
from app.models import (
    EmploymentType,
    ExternalJob,
    ExternalJobSkill,
    ExternalJobStatus,
    IngestionRun,
    IngestionSource,
    PayPeriod,
    RunStatus,
    Seniority,
    Skill,
    SourceStatus,
    Workplace,
)
from app.services.quality import check_listing, has_blocking

logger = logging.getLogger("nuvra.ingestion")

MAX_EVENTS = 200
COUNT_KEYS = (
    "fetched",
    "created",
    "updated",
    "unchanged",
    "duplicates",
    "rejected",
    "invalid",
    "expired",
    "requests",
    "bytes",
)
# Words that are also skill aliases: trusted from tags and titles, not from free text.
_FREE_TEXT_SKIP = {
    "next",
    "node",
    "content",
    "security",
    "rest",
    "spring",
    "sales",
    "communication",
    "leadership",
    "agile",
    "containers",
    "animation",
    "documentation",
    "excel",
    "go",
    "swift",
    "rust",
    "express",
    "elastic",
    "recruitment",
    "spreadsheets",
    "ui",
    "ux",
    "pm",
    "ba",
    "bd",
    "ml",
    "cv",
    "dl",
    "tf",
    "iac",
    "android",
    "ios",
    "angular",
}


class Gate(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def now_utc() -> datetime:
    return datetime.now(UTC)


async def ingest_matcher(db: AsyncSession) -> SkillMatcher:
    rows = (await db.scalars(select(Skill).where(Skill.category != "language_spoken"))).all()
    return SkillMatcher(
        [
            SkillTerm(
                str(s.id), s.name, tuple({s.name.lower(), s.slug, *(a.lower() for a in s.aliases)})
            )
            for s in rows
        ]
    )


def extract_skill_ids(matcher: SkillMatcher, item: NormalizedJob, limit: int = 15) -> list[str]:
    found: list[str] = []

    def add(skill_id: str) -> None:
        if skill_id not in found:
            found.append(skill_id)

    for tag in item.tags:
        term = matcher.lookup(tag)
        if term:
            add(term.skill_id)
    for term, _raw in matcher.find(f"{item.title}\n{' · '.join(item.tags)}"):
        add(term.skill_id)
    for term, raw in matcher.find(item.description):
        if raw.lower() in _FREE_TEXT_SKIP:
            continue
        add(term.skill_id)
    return found[:limit]


_WORDS = re.compile(r"[a-z0-9+#.]{2,}")


def _bag(text: str) -> Counter:
    return Counter(_WORDS.findall(text.lower()))


def _cosine(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    na = sum(v * v for v in a.values()) ** 0.5
    nb = sum(v * v for v in b.values()) ** 0.5
    return dot / (na * nb)


def duplicate_score(a: ExternalJob, b: ExternalJob) -> float:
    """Same company assumed. Title similarity and description word overlap, equally weighted."""
    title = SequenceMatcher(None, a.title.lower(), b.title.lower()).ratio()
    body = _cosine(_bag(a.description[:5000]), _bag(b.description[:5000]))
    if title < 0.75:
        return 0.0
    return round(0.5 * title + 0.5 * body, 3)


DUPLICATE_THRESHOLD = 0.82


async def _find_duplicate(db: AsyncSession, row: ExternalJob) -> tuple[ExternalJob, float] | None:
    others = (
        await db.scalars(
            select(ExternalJob)
            .where(
                ExternalJob.company_key == row.company_key,
                ExternalJob.id != row.id,
                ExternalJob.status == ExternalJobStatus.ACTIVE,
            )
            .order_by(ExternalJob.first_seen_at)
            .limit(50)
        )
    ).all()
    best: tuple[ExternalJob, float] | None = None
    for other in others:
        score = duplicate_score(row, other)
        if score >= DUPLICATE_THRESHOLD and (best is None or score > best[1]):
            best = (other, score)
    return best


async def _upsert(
    db: AsyncSession,
    source: IngestionSource,
    item: NormalizedJob,
    matcher: SkillMatcher,
    now: datetime,
) -> str:
    row = await db.scalar(
        select(ExternalJob).where(
            ExternalJob.source_id == source.id, ExternalJob.external_id == item.external_id
        )
    )
    digest = item.content_hash()
    if row is not None and row.content_hash == digest:
        row.last_seen_at = now
        if row.status == ExternalJobStatus.EXPIRED:
            row.status = ExternalJobStatus.ACTIVE
        return "unchanged"
    outcome = "updated"
    if row is None:
        row = ExternalJob(
            source_id=source.id, external_id=item.external_id, first_seen_at=now, tags=[]
        )
        db.add(row)
        outcome = "created"
    row.url = item.url
    row.title = item.title
    row.company_name = item.company_name
    row.company_key = company_key(item.company_name) or item.company_name.lower()[:200]
    row.location = item.location
    row.workplace = Workplace(item.workplace)
    row.employment_type = EmploymentType(item.employment_type) if item.employment_type else None
    row.seniority = Seniority(item.seniority) if item.seniority else None
    row.category = item.category
    row.tags = item.tags
    row.salary_min, row.salary_max = item.salary_min, item.salary_max
    row.currency = item.currency
    row.pay_period = PayPeriod(item.pay_period) if item.pay_period else None
    row.description = item.description
    row.posted_at = item.posted_at
    row.last_seen_at = now
    row.content_hash = digest
    row.is_demo = source.is_demo
    row.duplicate_of_id = None
    row.duplicate_score = None
    row.quality_flags = check_listing(
        title=item.title,
        description=item.description,
        pay_min=item.salary_min,
        pay_max=item.salary_max,
        pay_required=False,
    )
    row.status = ExternalJobStatus.ACTIVE
    await db.flush()
    await db.execute(delete(ExternalJobSkill).where(ExternalJobSkill.external_job_id == row.id))
    for skill_id in extract_skill_ids(matcher, item):
        db.add(ExternalJobSkill(external_job_id=row.id, skill_id=uuid.UUID(skill_id)))
    if has_blocking(row.quality_flags):
        row.status = ExternalJobStatus.HIDDEN
        return "rejected"
    dup = await _find_duplicate(db, row)
    if dup is not None:
        row.status = ExternalJobStatus.DUPLICATE
        row.duplicate_of_id = dup[0].id
        row.duplicate_score = dup[1]
        return "duplicate"
    return outcome


def check_gate(source: IngestionSource, trigger: str, now: datetime) -> None:
    if source.status != SourceStatus.APPROVED:
        raise Gate("source_not_approved", "The source has not been approved after a terms review.")
    if source.connector not in CONNECTORS:
        raise Gate("unknown_connector", "No connector is installed for this source.")
    if source.last_success_at and trigger == "schedule":
        due = source.last_success_at + timedelta(minutes=source.min_interval_minutes)
        if now < due:
            raise Gate("too_soon", "The source's minimum interval has not passed yet.")


async def execute_run(
    db: AsyncSession, run_id: uuid.UUID, *, transport: httpx.AsyncBaseTransport | None = None
) -> RunStatus | None:
    # Claim the run atomically so a redelivered task can't execute it twice.
    claimed = await db.execute(
        update(IngestionRun)
        .where(IngestionRun.id == run_id, IngestionRun.status == RunStatus.QUEUED)
        .values(status=RunStatus.RUNNING, started_at=now_utc())
        .returning(IngestionRun.id)
    )
    if claimed.first() is None:
        await db.rollback()
        return None
    await db.commit()
    run = await db.get(IngestionRun, run_id)
    source = await db.get(IngestionSource, run.source_id)
    started = time.perf_counter()
    now = now_utc()
    counts: Counter = Counter()
    events: list[dict] = []

    def event(kind: str, **data: object) -> None:
        if len(events) < MAX_EVENTS:
            events.append({"at": now_utc().isoformat(timespec="seconds"), "kind": kind, **data})

    status = RunStatus.SUCCEEDED
    error: tuple[str, str] | None = None
    source.last_run_at = now
    try:
        check_gate(source, run.trigger, now)
        connector = CONNECTORS[source.connector]()
        matcher = await ingest_matcher(db)
        event("started", connector=source.connector, limit=source.max_items_per_run)
        async with PoliteClient(delay_ms=source.request_delay_ms, transport=transport) as client:
            try:
                async for raw in connector.fetch(client, source.max_items_per_run):
                    counts["fetched"] += 1
                    try:
                        item = connector.normalize(raw)
                    except InvalidItem as exc:
                        counts["invalid"] += 1
                        event("invalid", code=exc.code)
                        continue
                    outcome = await _upsert(db, source, item, matcher, now)
                    counts[{"duplicate": "duplicates"}.get(outcome, outcome)] += 1
                    if outcome == "rejected":
                        event("rejected", external_id=item.external_id, code="quality_gate")
                    if counts["fetched"] % 25 == 0:
                        await db.commit()
            finally:
                counts["requests"] += client.requests
                counts["bytes"] += client.bytes
        expired = await db.execute(
            update(ExternalJob)
            .where(
                ExternalJob.source_id == source.id,
                ExternalJob.status == ExternalJobStatus.ACTIVE,
                ExternalJob.last_seen_at < now - timedelta(days=source.expire_after_days),
            )
            .values(status=ExternalJobStatus.EXPIRED)
        )
        counts["expired"] += expired.rowcount or 0
        source.last_success_at = now
        if counts["invalid"] and counts["invalid"] == counts["fetched"]:
            status = RunStatus.PARTIAL
    except Gate as exc:
        status, error = RunStatus.SKIPPED, (exc.code, str(exc))
    except SourceBlocked as exc:
        source.status = SourceStatus.PAUSED
        source.status_reason = f"Paused automatically: {exc} ({exc.code})."
        status = RunStatus.SKIPPED if counts["fetched"] == 0 else RunStatus.PARTIAL
        error = (exc.code, str(exc))
    except FetchError as exc:
        status = RunStatus.FAILED if counts["fetched"] == 0 else RunStatus.PARTIAL
        error = (exc.code, str(exc))
    except Exception:  # noqa: BLE001 - recorded on the run; details stay in server logs
        logger.exception("ingestion run crashed", extra={"run_id": str(run_id)})
        await db.rollback()
        run = await db.get(IngestionRun, run_id)
        source = await db.get(IngestionSource, run.source_id)
        status, error = RunStatus.FAILED, ("internal_error", "The run failed unexpectedly.")

    if error:
        event("stopped", code=error[0])
    else:
        event("finished")
    run.status = status
    run.finished_at = now_utc()
    run.duration_ms = int((time.perf_counter() - started) * 1000)
    run.counts = {k: int(counts.get(k, 0)) for k in COUNT_KEYS}
    run.events = events
    run.error_code, run.error_message = error if error else (None, None)
    await db.commit()
    logger.info(
        "ingestion run finished",
        extra={
            "source": source.key,
            "run_id": str(run_id),
            "status": status.value,
            "duration_ms": run.duration_ms,
            "counts": run.counts,
        },
    )
    return status


async def create_run(
    db: AsyncSession, source: IngestionSource, *, trigger: str, actor_id: uuid.UUID | None
) -> IngestionRun:
    run = IngestionRun(
        source_id=source.id,
        trigger=trigger,
        triggered_by_id=actor_id,
        status=RunStatus.QUEUED,
        created_at=now_utc(),
        counts={},
        events=[],
    )
    db.add(run)
    await db.flush()
    return run


async def has_open_run(db: AsyncSession, source_id: uuid.UUID) -> bool:
    """A queued/running run newer than 30 minutes blocks another (stale ones are ignored)."""
    recent = now_utc() - timedelta(minutes=30)
    return bool(
        await db.scalar(
            select(func.count())
            .select_from(IngestionRun)
            .where(
                IngestionRun.source_id == source_id,
                IngestionRun.status.in_([RunStatus.QUEUED, RunStatus.RUNNING]),
                IngestionRun.created_at > recent,
            )
        )
    )


async def due_sources(db: AsyncSession) -> list[IngestionSource]:
    now = now_utc()
    sources = (
        await db.scalars(
            select(IngestionSource).where(IngestionSource.status == SourceStatus.APPROVED)
        )
    ).all()
    due = []
    for s in sources:
        last = s.last_success_at or s.last_run_at
        if last is None or now >= last + timedelta(minutes=s.min_interval_minutes):
            if not await has_open_run(db, s.id):
                due.append(s)
    return due
