"""Ingestion: normalisation, connectors (recorded-shape fixtures, no live calls), the compliance
gate, quality gate, de-duplication and run observability."""

from __future__ import annotations

import json
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import select, update

from app.db.session import get_sessionmaker
from app.ingestion.catalog import sync_catalog
from app.ingestion.connectors import ArbeitnowConnector, RemotiveConnector, demo_feed
from app.ingestion.normalize import (
    InvalidItem,
    company_key,
    html_to_text,
    infer_employment,
    infer_seniority,
    parse_salary,
)
from app.ingestion.runner import create_run, execute_run
from app.models import (
    ExternalJob,
    ExternalJobSkill,
    ExternalJobStatus,
    IngestionSource,
    RunStatus,
    Skill,
    SourceStatus,
)

LONG = (
    "<p>We are a remote-first team building developer tools used by thousands of engineers.</p>"
    "<ul><li>Build APIs with Python and FastAPI</li><li>Model data in PostgreSQL</li>"
    "<li>Deploy with Docker</li></ul><p>Clear salary, kind code review, flexible hours and a "
    "learning budget. We hire across time zones.</p>"
)


def remotive_payload(extra: list[dict] | None = None) -> dict:
    jobs = [
        {
            "id": 101,
            "url": "https://remotive.com/remote-jobs/software-dev/backend-engineer-101",
            "title": "Senior Backend Engineer",
            "company_name": "Calm Tools Inc.",
            "category": "Software Development",
            "tags": ["python", "postgres", "docker"],
            "job_type": "full_time",
            "publication_date": "2026-12-10T09:00:00",
            "candidate_required_location": "Worldwide",
            "salary": "$60k - $80k",
            "description": LONG + "<script>alert('x')</script>",
        },
        {
            "id": 102,
            "url": "https://remotive.com/remote-jobs/sales/easy-money-102",
            "title": "Remote Assistant",
            "company_name": "Quick Cash",
            "tags": [],
            "job_type": "contract",
            "publication_date": "2026-12-11T09:00:00",
            "candidate_required_location": "Anywhere",
            "salary": "",
            "description": LONG + "<p>Pay a registration fee via Western Union to start.</p>",
        },
        {"id": 103, "title": "No URL", "company_name": "X", "description": LONG},
    ]
    return {"job-count": len(jobs), "jobs": jobs + (extra or [])}


def arbeitnow_payload() -> dict:
    return {
        "data": [
            {
                "slug": "calm-tools-senior-backend-engineer",
                "company_name": "Calm Tools",
                "title": "Senior Backend Engineer",
                "description": LONG,
                "remote": True,
                "url": "https://www.arbeitnow.com/jobs/companies/calm-tools/senior-backend",
                "tags": ["Python"],
                "job_types": ["full time"],
                "location": "Berlin",
                "created_at": 1765357200,
            }
        ],
        "links": {"next": None},
    }


def transport(routes: dict[str, httpx.Response | tuple[int, str]], calls: list[str]):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        for prefix, resp in routes.items():
            if str(request.url).startswith(prefix):
                if isinstance(resp, tuple):
                    return httpx.Response(resp[0], text=resp[1])
                return resp
        return httpx.Response(404, text="not found")

    return httpx.MockTransport(handler)


async def _source(db, key: str, status: SourceStatus = SourceStatus.APPROVED) -> IngestionSource:
    await sync_catalog(db)
    await db.execute(
        update(IngestionSource)
        .where(IngestionSource.key == key)
        .values(status=status, request_delay_ms=0, status_reason=None, last_run_at=None)
    )
    await db.commit()
    return await db.scalar(select(IngestionSource).where(IngestionSource.key == key))


async def _run(db, source, tp) -> tuple:
    run = await create_run(db, source, trigger="manual", actor_id=None)
    await db.commit()
    status = await execute_run(db, run.id, transport=tp)
    await db.refresh(run)
    return status, run


# ── Pure functions ─────────────────────────────────────────────────────────────


def test_normalisation_helpers():
    text = html_to_text(
        "<h2>Role</h2><p>Hi <b>there</b><script>steal()</script></p><ul><li>A</li></ul>"
    )
    assert "<" not in text and "steal" not in text and "• A" in text
    assert parse_salary("$40k - $60k") == (Decimal(40000), Decimal(60000), "USD", "year")
    assert parse_salary("€25 - 35 / hour")[2:] == ("EUR", "hour")
    assert parse_salary("PKR 300,000 per month") == (Decimal(300000), None, "PKR", "month")
    assert parse_salary("competitive") == (None, None, None, None)
    assert infer_seniority("Sr. Data Engineer") == "senior"
    assert infer_seniority("Staff Engineer") == "lead"
    assert infer_seniority("Data Engineer") is None  # unknown stays unknown
    assert infer_employment(["full time"]) == "full_time"
    assert infer_employment("freelance") == "contract"
    assert company_key("Calm Tools Inc.") == company_key("calm tools") == "calmtools"


def test_connector_normalisation():
    remotive = RemotiveConnector()
    item = remotive.normalize(remotive_payload()["jobs"][0])
    assert item.workplace == "remote" and item.seniority == "senior"
    assert item.salary_min == Decimal(60000) and item.currency == "USD"
    assert "<" not in item.description and "alert" not in item.description
    with pytest.raises(InvalidItem):
        remotive.normalize(remotive_payload()["jobs"][2])
    with pytest.raises(InvalidItem):
        remotive.normalize({**remotive_payload()["jobs"][0], "url": "javascript:alert(1)"})
    arb = ArbeitnowConnector().normalize(arbeitnow_payload()["data"][0])
    assert arb.posted_at is not None and arb.employment_type == "full_time"
    feed = demo_feed(5)
    assert len(feed) == 5 and all("(demo)" in r["company"] for r in feed)


# ── Runner ─────────────────────────────────────────────────────────────────────


async def test_compliance_gate_blocks_unapproved_sources():
    calls: list[str] = []
    async with get_sessionmaker()() as db:
        source = await _source(db, "remotive", SourceStatus.PENDING_REVIEW)
        status, run = await _run(db, source, transport({}, calls))
    assert status == RunStatus.SKIPPED and run.error_code == "source_not_approved"
    assert calls == []  # not a single request before approval


async def test_remotive_run_quality_gate_and_idempotency():
    calls: list[str] = []
    tp = transport(
        {
            "https://remotive.com/robots.txt": (404, ""),
            "https://remotive.com/api/remote-jobs": httpx.Response(200, json=remotive_payload()),
        },
        calls,
    )
    async with get_sessionmaker()() as db:
        source = await _source(db, "remotive")
        status, run = await _run(db, source, tp)
        assert status == RunStatus.SUCCEEDED, run.error_message
        c = run.counts
        assert (c["fetched"], c["created"], c["rejected"], c["invalid"]) == (3, 1, 1, 1)
        assert c["requests"] == 2 and c["bytes"] > 0
        assert any(e["kind"] == "invalid" and e["code"] == "missing_url" for e in run.events)
        assert "description" not in json.dumps(run.events)  # no raw content in events

        good = await db.scalar(select(ExternalJob).where(ExternalJob.external_id == "101"))
        bad = await db.scalar(select(ExternalJob).where(ExternalJob.external_id == "102"))
        assert good.status == ExternalJobStatus.ACTIVE and bad.status == ExternalJobStatus.HIDDEN
        assert "<script" not in good.description
        skills = set(
            (
                await db.scalars(
                    select(Skill.name)
                    .join(ExternalJobSkill, ExternalJobSkill.skill_id == Skill.id)
                    .where(ExternalJobSkill.external_job_id == good.id)
                )
            ).all()
        )
        assert {"Python", "PostgreSQL", "Docker", "FastAPI"} <= skills

        # Second run: nothing new, nothing duplicated.
        status, run = await _run(db, source, tp)
        assert run.counts["unchanged"] == 2 and run.counts["created"] == 0


async def test_cross_source_duplicates_are_flagged():
    calls: list[str] = []
    tp = transport(
        {
            "https://www.arbeitnow.com/robots.txt": (200, "User-agent: *\nDisallow: /admin\n"),
            "https://www.arbeitnow.com/api/job-board-api": httpx.Response(
                200, json=arbeitnow_payload()
            ),
        },
        calls,
    )
    async with get_sessionmaker()() as db:
        source = await _source(db, "arbeitnow")
        status, run = await _run(db, source, tp)
        assert status == RunStatus.SUCCEEDED, run.error_message
        assert run.counts["duplicates"] == 1
        dup = await db.scalar(
            select(ExternalJob).where(
                ExternalJob.external_id == "calm-tools-senior-backend-engineer"
            )
        )
        assert dup.status == ExternalJobStatus.DUPLICATE and dup.duplicate_of_id is not None
        assert float(dup.duplicate_score) >= 0.82


@pytest.mark.parametrize(
    ("routes", "code"),
    [
        (
            {
                "https://www.arbeitnow.com/robots.txt": (200, "User-agent: *\nDisallow: /api/\n"),
            },
            "robots_disallowed",
        ),
        (
            {
                "https://www.arbeitnow.com/robots.txt": (404, ""),
                "https://www.arbeitnow.com/api/job-board-api": (403, "forbidden"),
            },
            "access_denied",
        ),
    ],
)
async def test_refusals_pause_the_source(routes, code):
    calls: list[str] = []
    async with get_sessionmaker()() as db:
        source = await _source(db, "arbeitnow")
        status, run = await _run(db, source, transport(routes, calls))
        await db.refresh(source)
    assert status == RunStatus.SKIPPED and run.error_code == code
    assert source.status == SourceStatus.PAUSED and code in source.status_reason
