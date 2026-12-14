"""The fixed catalogue of sources the platform knows how to read.

Adding a source is a code change reviewed like any other: a connector, a terms summary, an
attribution line and polite limits. The summaries help the reviewer; they do not replace reading
the source's current terms before approving it.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import IngestionSource, SourceStatus


@dataclass(frozen=True)
class SourceSpec:
    key: str
    name: str
    connector: str
    homepage_url: str
    terms_url: str | None
    terms_summary: str
    attribution: str
    is_demo: bool = False
    min_interval_minutes: int = 360
    max_items_per_run: int = 100
    request_delay_ms: int = 1500
    expire_after_days: int = 30


CATALOG: tuple[SourceSpec, ...] = (
    SourceSpec(
        key="remotive",
        name="Remotive",
        connector="remotive",
        homepage_url="https://remotive.com",
        terms_url="https://github.com/remotive-com/remote-jobs-api",
        terms_summary=(
            "Public remote-jobs API. Its notice asks users to credit Remotive as the source, link "
            "back to each listing's Remotive URL, and keep requests to a few per day; listings may "
            "be delayed. Confirm the current notice before approving."
        ),
        attribution="Listed on Remotive",
        min_interval_minutes=360,  # ≤ 4 runs a day
        max_items_per_run=100,
    ),
    SourceSpec(
        key="arbeitnow",
        name="Arbeitnow",
        connector="arbeitnow",
        homepage_url="https://www.arbeitnow.com",
        terms_url="https://www.arbeitnow.com/blog/job-board-api",
        terms_summary=(
            "Free public job-board API (no key) with European and remote roles. Link back to the "
            "original listing and keep the request rate low. Confirm the current terms before "
            "approving."
        ),
        attribution="Listed on Arbeitnow",
        min_interval_minutes=360,
        max_items_per_run=100,
        request_delay_ms=2000,
    ),
    SourceSpec(
        key="demo-partner",
        name="Demo partner feed",
        connector="demo_feed",
        homepage_url="https://example.com/demo-partner",
        terms_url=None,
        terms_summary=(
            "Built-in synthetic feed in the partner-feed format, for local development and demos. "
            "Makes no network requests. Every listing is labelled demo."
        ),
        attribution="Demo partner feed (sample data)",
        is_demo=True,
        min_interval_minutes=1,
        max_items_per_run=40,
        request_delay_ms=0,
    ),
)
BY_KEY = {s.key: s for s in CATALOG}


async def sync_catalog(db: AsyncSession) -> int:
    """Insert missing sources and refresh descriptive fields. Never changes approval status."""
    existing = {s.key: s for s in (await db.scalars(select(IngestionSource))).all()}
    added = 0
    for spec in CATALOG:
        row = existing.get(spec.key)
        if row is None:
            row = IngestionSource(key=spec.key, status=SourceStatus.PENDING_REVIEW)
            db.add(row)
            added += 1
        row.name = spec.name
        row.connector = spec.connector
        row.homepage_url = spec.homepage_url
        row.terms_url = spec.terms_url
        row.terms_summary = spec.terms_summary
        row.attribution = spec.attribution
        row.is_demo = spec.is_demo
        row.min_interval_minutes = spec.min_interval_minutes
        row.max_items_per_run = spec.max_items_per_run
        row.request_delay_ms = spec.request_delay_ms
        row.expire_after_days = spec.expire_after_days
    await db.flush()
    return added
