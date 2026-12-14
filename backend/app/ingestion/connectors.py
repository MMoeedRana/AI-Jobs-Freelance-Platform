"""Source connectors. Each yields raw records and normalises one record at a time.

Record shapes follow each source's public API documentation; the tests use recorded-shape
fixtures, never live calls.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import numpy as np

from app.ingestion.http import PoliteClient
from app.ingestion.normalize import (
    InvalidItem,
    NormalizedJob,
    clean_line,
    html_to_text,
    infer_employment,
    infer_seniority,
    parse_datetime,
    parse_salary,
    safe_url,
)


class Connector:
    key: str

    async def fetch(self, client: PoliteClient, limit: int) -> AsyncIterator[dict]:
        raise NotImplementedError
        yield {}  # pragma: no cover

    def normalize(self, raw: dict) -> NormalizedJob:
        raise NotImplementedError


def _require(raw: dict, *keys: str) -> None:
    for key in keys:
        if raw.get(key) in (None, ""):
            raise InvalidItem(f"missing_{key}")


def _location(raw: str | None) -> str | None:
    text = clean_line(raw, 200)
    return text or None


# ── Remotive ───────────────────────────────────────────────────────────────────


class RemotiveConnector(Connector):
    key = "remotive"
    url = "https://remotive.com/api/remote-jobs"

    async def fetch(self, client: PoliteClient, limit: int) -> AsyncIterator[dict]:
        data = await client.get_json(self.url, params={"limit": limit})
        jobs = data.get("jobs") if isinstance(data, dict) else None
        if not isinstance(jobs, list):
            from app.ingestion.http import FetchError

            raise FetchError("unexpected_shape", "the response had no jobs list")
        for raw in jobs[:limit]:
            if isinstance(raw, dict):
                yield raw

    def normalize(self, raw: dict) -> NormalizedJob:
        _require(raw, "id", "url", "title", "company_name", "description")
        url = safe_url(raw["url"])
        if url is None:
            raise InvalidItem("unsafe_url")
        lo, hi, currency, period = parse_salary(raw.get("salary"))
        title = clean_line(raw["title"], 200)
        tags = [clean_line(t, 60) for t in (raw.get("tags") or []) if isinstance(t, str)][:20]
        return NormalizedJob(
            external_id=str(raw["id"])[:200],
            url=url,
            title=title,
            company_name=clean_line(raw["company_name"], 200),
            description=html_to_text(raw["description"]),
            workplace="remote",
            location=_location(raw.get("candidate_required_location")),
            employment_type=infer_employment(raw.get("job_type")),
            seniority=infer_seniority(title),
            category=clean_line(raw.get("category"), 80) or None,
            tags=[t for t in tags if t],
            salary_min=lo,
            salary_max=hi,
            currency=currency,
            pay_period=period,
            posted_at=parse_datetime(raw.get("publication_date")),
        )


# ── Arbeitnow ──────────────────────────────────────────────────────────────────


class ArbeitnowConnector(Connector):
    key = "arbeitnow"
    url = "https://www.arbeitnow.com/api/job-board-api"
    max_pages = 5

    async def fetch(self, client: PoliteClient, limit: int) -> AsyncIterator[dict]:
        from app.ingestion.http import FetchError

        url: str | None = self.url
        seen = 0
        pages = 0
        while url and seen < limit and pages < self.max_pages:
            data = await client.get_json(url)
            pages += 1
            items = data.get("data") if isinstance(data, dict) else None
            if not isinstance(items, list):
                raise FetchError("unexpected_shape", "the response had no data list")
            for raw in items:
                if seen >= limit:
                    return
                if isinstance(raw, dict):
                    seen += 1
                    yield raw
            nxt = (data.get("links") or {}).get("next") if isinstance(data, dict) else None
            # Only follow pagination on the same API path.
            url = nxt if isinstance(nxt, str) and nxt.startswith(self.url) else None

    def normalize(self, raw: dict) -> NormalizedJob:
        _require(raw, "slug", "url", "title", "company_name", "description")
        url = safe_url(raw["url"])
        if url is None:
            raise InvalidItem("unsafe_url")
        title = clean_line(raw["title"], 200)
        remote = bool(raw.get("remote"))
        location = _location(raw.get("location"))
        if not remote and not location:
            raise InvalidItem("missing_location")
        tags = [clean_line(t, 60) for t in (raw.get("tags") or []) if isinstance(t, str)][:20]
        types = [t for t in (raw.get("job_types") or []) if isinstance(t, str)]
        return NormalizedJob(
            external_id=str(raw["slug"])[:200],
            url=url,
            title=title,
            company_name=clean_line(raw["company_name"], 200),
            description=html_to_text(raw["description"]),
            workplace="remote" if remote else "onsite",
            location=location,
            employment_type=infer_employment(types),
            seniority=infer_seniority(title),
            tags=[t for t in tags if t],
            posted_at=parse_datetime(raw.get("created_at")),
        )


# ── Partner feed (and the built-in demo feed) ──────────────────────────────────


class PartnerFeedConnector(Connector):
    """Nuvra partner feed v1: a JSON list of jobs with explicit, typed fields.

    {"jobs": [{"id", "url", "title", "company", "description_html", "workplace",
               "location", "employment_type", "seniority", "skills": [..],
               "salary": {"min", "max", "currency", "period"}, "posted_at"}]}
    """

    key = "partner_feed"
    _WORKPLACES = {"remote", "hybrid", "onsite"}
    _SENIORITIES = {"intern", "junior", "mid", "senior", "lead", "executive"}
    _EMPLOYMENT = {"full_time", "part_time", "contract", "internship", "temporary"}
    _PERIODS = {"hour", "month", "year"}

    def normalize(self, raw: dict) -> NormalizedJob:
        _require(raw, "id", "url", "title", "company", "description_html")
        url = safe_url(raw["url"])
        if url is None:
            raise InvalidItem("unsafe_url")
        workplace = raw.get("workplace") if raw.get("workplace") in self._WORKPLACES else "remote"
        location = _location(raw.get("location"))
        if workplace != "remote" and not location:
            raise InvalidItem("missing_location")
        salary = raw.get("salary") or {}
        lo = hi = None
        currency = period = None
        try:
            if salary.get("min") is not None:
                lo = Decimal(str(salary["min"]))
            if salary.get("max") is not None:
                hi = Decimal(str(salary["max"]))
        except ArithmeticError as exc:
            raise InvalidItem("invalid_salary") from exc
        if lo is not None or hi is not None:
            currency = str(salary.get("currency") or "").upper()[:3] or None
            period = salary.get("period") if salary.get("period") in self._PERIODS else None
            if currency is None or period is None or (lo and hi and lo > hi):
                lo = hi = None
                currency = period = None
        title = clean_line(raw["title"], 200)
        return NormalizedJob(
            external_id=str(raw["id"])[:200],
            url=url,
            title=title,
            company_name=clean_line(raw["company"], 200),
            description=html_to_text(raw["description_html"]),
            workplace=workplace,
            location=location,
            employment_type=raw.get("employment_type")
            if raw.get("employment_type") in self._EMPLOYMENT
            else None,
            seniority=raw.get("seniority")
            if raw.get("seniority") in self._SENIORITIES
            else infer_seniority(title),
            category=clean_line(raw.get("category"), 80) or None,
            tags=[clean_line(s, 60) for s in (raw.get("skills") or []) if isinstance(s, str)][:20],
            salary_min=lo,
            salary_max=hi,
            currency=currency,
            pay_period=period,
            posted_at=parse_datetime(raw.get("posted_at")),
        )


class DemoFeedConnector(PartnerFeedConnector):
    """Synthetic records in the partner-feed format. No network. Labelled demo everywhere."""

    key = "demo_feed"

    async def fetch(self, client: PoliteClient, limit: int) -> AsyncIterator[dict]:
        for raw in demo_feed(limit):
            yield raw


def demo_feed(limit: int = 40, seed: int = 11) -> list[dict]:
    from app.ml.occupations import CITIES, OCCUPATIONS

    rng = np.random.default_rng(seed)
    companies = (
        "Sample Labs",
        "Example Studio",
        "Demo Fintech",
        "Placeholder Health",
        "Test Logistics",
        "Mock Commerce",
        "Fictional Media",
        "Sandbox Energy",
    )
    levels = ("junior", "mid", "mid", "senior", "lead")
    monthly = {"junior": 900, "mid": 1800, "senior": 3200, "lead": 4500}
    now = datetime.now(UTC)
    out = []
    for i in range(limit):
        occ = OCCUPATIONS[i % len(OCCUPATIONS)]
        level = levels[int(rng.integers(len(levels)))]
        title = occ.titles[int(rng.integers(len(occ.titles)))]
        title = f"{level.capitalize()} {title}" if level != "mid" else title
        workplace = ("remote", "remote", "hybrid", "onsite")[int(rng.integers(4))]
        city, country = CITIES[int(rng.integers(5))]  # Pakistan-first demo pilot
        skills = list(occ.core) + list(occ.optional[: int(rng.integers(0, 3))])
        pay = monthly[level] * float(rng.uniform(0.85, 1.15))
        body = (
            f"<p><strong>Sample listing for demonstration.</strong> You will {occ.blurb}.</p>"
            f"<ul>{''.join(f'<li>{s}</li>' for s in skills)}</ul>"
            "<p>Small team, clear goals, published pay. Applications are handled on the partner's "
            "site.</p>"
        )
        out.append(
            {
                "id": f"demo-{i:03d}",
                "url": f"https://example.com/demo-partner/jobs/{i:03d}",
                "title": title,
                "company": f"{companies[i % len(companies)]} (demo)",
                "description_html": body,
                "workplace": workplace,
                "location": None if workplace == "remote" else f"{city}, {country}",
                "employment_type": "contract" if i % 5 == 0 else "full_time",
                "seniority": level,
                "category": occ.family.capitalize(),
                "skills": skills,
                "salary": {
                    "min": round(pay * 0.9),
                    "max": round(pay * 1.1),
                    "currency": "USD",
                    "period": "month",
                },
                "posted_at": (now - timedelta(hours=6 * i)).isoformat(),
            }
        )
    return out


CONNECTORS: dict[str, type[Connector]] = {
    "remotive": RemotiveConnector,
    "arbeitnow": ArbeitnowConnector,
    "demo_feed": DemoFeedConnector,
}
