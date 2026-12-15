"""Job discovery: parse → search → rank → explain. Read-only by design.

The user describes what they want in their own words ("remote senior React roles over 4k",
"small SQL projects"). **parse** turns that into filters: a rule parser always runs; a model may
add role keywords and a location, but every skill, number and workplace it returns must be backed
by the user's own words and the skill taxonomy, so the model can't widen or invent a search.
**search** runs one tool across published jobs, approved partner listings and open projects;
**rank** orders by the user's fit (job-fit model for jobs, skill overlap for projects) and by how
many requested skills each listing has; **explain** gives each result reasons drawn only from the
listing's own fields.

The agent never saves, applies or contacts anyone. Saving is the user's own click on the normal
save button, so the agent holds no write tool at all.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Literal

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.ai.agents.runtime import Runtime, node
from app.ai.prompts import DISCOVERY_PARSE
from app.ai.rag.retrieve import query_terms
from app.ai.safety import clean, injection_signals, untrusted
from app.ai.tools import SEARCH_LISTINGS
from app.models import Skill

WORKFLOW = "job_discovery"
NOTICE = "Nuvra never applies or saves on your behalf. Save the listings you like yourself."

_KIND_PROJECTS = re.compile(
    r"\b(projects?|freelanc\w*|gigs?|clients?|contract work|one-?off)\b", re.I
)
_KIND_JOBS = re.compile(
    r"\b(jobs?|roles?|positions?|internships?|vacanc\w*|openings?|full[- ]time|part[- ]time|careers?|employment)\b",
    re.I,
)
_WORKPLACE = [
    ("remote", re.compile(r"\b(remote|work from home|wfh|anywhere)\b", re.I)),
    ("hybrid", re.compile(r"\bhybrid\b", re.I)),
    ("onsite", re.compile(r"\b(on-?site|in[- ]office|office[- ]based|in person)\b", re.I)),
]
_SENIORITY = [
    ("intern", re.compile(r"\b(intern|internship)s?\b", re.I)),
    ("junior", re.compile(r"\b(junior|entry[- ]level|graduate|jr\.?)\b", re.I)),
    ("mid", re.compile(r"\b(mid[- ]?level|mid|intermediate)\b", re.I)),
    ("senior", re.compile(r"\b(senior|sr\.?|experienced)\b", re.I)),
    ("lead", re.compile(r"\b(lead|principal|staff|head of)\b", re.I)),
]
_MONEY = re.compile(
    r"(?:over|above|at least|min(?:imum)?|from|more than|starting at|>\s?)\s*"
    r"(?:[$€£]|usd|pkr|eur|gbp)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k)?\b"
    r"|(?:[$€£]|usd|pkr|eur|gbp)\s*(\d[\d,]*(?:\.\d+)?)\s*(k)?\s*\+"
    r"|\b(\d[\d,]*(?:\.\d+)?)\s*(k)?\s*\+",
    re.I,
)
_LOCATION = re.compile(r"\b(?:in|based in|near|around)\s+([A-Z][a-zA-Z]+(?:[ ,]+[A-Z][a-zA-Z]+)?)")
_NOISE = {
    "job",
    "jobs",
    "role",
    "roles",
    "position",
    "positions",
    "project",
    "projects",
    "work",
    "remote",
    "hybrid",
    "onsite",
    "office",
    "find",
    "show",
    "looking",
    "want",
    "need",
    "me",
    "over",
    "above",
    "least",
    "min",
    "minimum",
    "from",
    "more",
    "than",
    "salary",
    "budget",
    "pay",
    "paying",
    "per",
    "month",
    "year",
    "hour",
    "week",
    "freelance",
    "gig",
    "gigs",
    "junior",
    "senior",
    "mid",
    "lead",
    "level",
    "entry",
    "intern",
    "internship",
    "small",
    "big",
    "new",
    "good",
    "best",
    "some",
    "any",
    "full",
    "part",
    "time",
    "based",
    "near",
    "around",
    "anywhere",
    "home",
    "contract",
    "openings",
    "opening",
    "usd",
    "pkr",
}

Kind = Literal["jobs", "projects", "both"]


class FiltersOut(BaseModel):
    kind: Kind = "both"
    keywords: list[str] = []
    skills: list[str] = []  # display names
    skill_slugs: list[str] = []
    workplace: Literal["remote", "hybrid", "onsite"] | None = None
    location: str | None = None
    min_salary: Decimal | None = None
    min_budget: Decimal | None = None
    seniority: Literal["intern", "junior", "mid", "senior", "lead"] | None = None


class ResultOut(BaseModel):
    kind: Literal["job", "partner", "project"]
    id: str
    title: str
    organization: str
    link: str
    workplace: str | None = None
    location: str | None = None
    pay: str | None = None
    fit_score: float | None = None
    fit_band: str | None = None
    fit_label: str | None = None
    matched: list[str] = []
    missing: list[str] = []
    requested_matched: list[str] = []
    reasons: list[str] = []
    saved: bool = False


class DiscoveryState(BaseModel):
    request: str = Field(max_length=300)
    signals: list[str] = []
    filters: FiltersOut | None = None
    parse_source: Literal["llm", "rules"] | None = None
    results: list[ResultOut] = []
    counts: dict[str, int] = {}
    relaxed: bool = False


class ParseOut(BaseModel):
    kind: Kind = "both"
    keywords: list[str] = Field(default_factory=list, max_length=6)
    skills: list[str] = Field(default_factory=list, max_length=10)
    workplace: str | None = None
    location: str | None = None
    min_salary: float | None = None
    min_budget: float | None = None
    seniority: str | None = None


# ── Parsing (rules) ────────────────────────────────────────────────────────────


def _amount(num: str, k: str | None) -> Decimal:
    v = Decimal(num.replace(",", ""))
    return v * 1000 if k else v


def _skill_hits(text: str, taxonomy: list[tuple[str, str, list[str]]]) -> list[tuple[str, str]]:
    """Taxonomy skills named in the text, in order. A match inside a longer one is dropped, so
    "React Native" doesn't also mean "React"."""
    low = text.lower()
    hits: list[tuple[int, int, str, str]] = []
    for slug, name, aliases in taxonomy:
        best = None
        for term in {name, *(aliases or [])}:
            if len(term) < 2:
                continue
            m = re.search(rf"(?<![a-z0-9]){re.escape(term.lower())}(?![a-z0-9+#])", low)
            if m and (best is None or m.end() - m.start() > best[1] - best[0]):
                best = (m.start(), m.end())
        if best:
            hits.append((best[0], best[1], slug, name))
    kept = [
        h
        for h in hits
        if not any(
            o is not h and o[0] <= h[0] and h[1] <= o[1] and (o[1] - o[0]) > (h[1] - h[0])
            for o in hits
        )
    ]
    return [(s, n) for _a, _b, s, n in sorted(kept)]


def parse_request(text: str, taxonomy: list[tuple[str, str, list[str]]]) -> FiltersOut:
    """The deterministic parser (and the yardstick the model's parse is checked against)."""
    projects, jobs = bool(_KIND_PROJECTS.search(text)), bool(_KIND_JOBS.search(text))
    kind: Kind = (
        "projects" if projects and not jobs else ("jobs" if jobs and not projects else "both")
    )
    workplace = next((w for w, rx in _WORKPLACE if rx.search(text)), None)
    seniority = next((s for s, rx in _SENIORITY if rx.search(text)), None)
    skills = _skill_hits(text, taxonomy)
    amount = None
    m = _MONEY.search(text)
    if m:
        num = m.group(1) or m.group(3) or m.group(5)
        k = m.group(2) or m.group(4) or m.group(6)
        amount = _amount(num, k)
    location = None
    lm = _LOCATION.search(text)
    skill_words = {n.lower() for _s, n in skills}
    if lm and lm.group(1).lower() not in skill_words:
        location = lm.group(1).strip(" ,")
    used = skill_words | {(location or "").lower()}
    keywords = []
    for t in query_terms(text):
        if t in _NOISE or t.isdigit() or t in used or any(t in w.split() for w in used):
            continue
        if re.fullmatch(r"\d+k?", t):
            continue
        keywords.append(t)
    return FiltersOut(
        kind=kind,
        keywords=keywords[:4],
        skills=[n for _s, n in skills][:8],
        skill_slugs=[s for s, _n in skills][:8],
        workplace=workplace,
        location=location,
        min_salary=amount if kind != "projects" else None,
        min_budget=amount if kind == "projects" else None,
        seniority=seniority,
    )


def merge_model_parse(
    text: str, rules: FiltersOut, model: ParseOut, taxonomy: list[tuple[str, str, list[str]]]
) -> tuple[FiltersOut, int]:
    """Accept only what the user's words support. Returns the merged filters and how many model
    values were dropped."""
    dropped = 0
    low = text.lower()
    by_name: dict[str, tuple[str, str]] = {}
    for slug, name, aliases in taxonomy:
        for term in {name, *(aliases or [])}:
            by_name[term.lower()] = (slug, name)
    skills = list(zip(rules.skill_slugs, rules.skills, strict=False))
    for s in model.skills:
        hit = by_name.get(s.strip().lower())
        mentioned = hit and any(t for t, v in by_name.items() if v == hit and t in low)
        if hit and mentioned:
            if hit not in skills:
                skills.append(hit)
        else:
            dropped += 1
    keywords = list(rules.keywords)
    for k in model.keywords:
        k = clean(k, 40).strip().lower()
        if k and k in low and k not in keywords and k not in _NOISE and not k.isdigit():
            keywords.append(k)
        elif k and k not in low:
            dropped += 1
    digits = set(re.findall(r"\d[\d,]*", text))

    def backed(v: float | None) -> bool:
        if v is None:
            return True
        raw = f"{v:,.0f}".replace(",", "")
        return any(raw.startswith(d.replace(",", "")) for d in digits)

    min_salary, min_budget = rules.min_salary, rules.min_budget
    if model.min_salary is not None and min_salary is None and min_budget is None:
        if backed(model.min_salary):
            min_salary = Decimal(str(model.min_salary))
        else:
            dropped += 1
    if model.min_budget is not None and min_budget is None and min_salary is None:
        if backed(model.min_budget):
            min_budget = Decimal(str(model.min_budget))
        else:
            dropped += 1
    location = rules.location
    if model.location and not location:
        loc = clean(model.location, 80).strip()
        if loc and loc.lower() in low:
            location = loc
        else:
            dropped += 1
    # Workplace, seniority and kind come from the rules only: they are explicit words.
    for field, val in (("workplace", model.workplace), ("seniority", model.seniority)):
        if val and val != getattr(rules, field):
            dropped += 1
    return (
        rules.model_copy(
            update={
                "keywords": keywords[:4],
                "skills": [n for _s, n in skills][:8],
                "skill_slugs": [s for s, _n in skills][:8],
                "location": location,
                "min_salary": min_salary,
                "min_budget": min_budget,
            }
        ),
        dropped,
    )


# ── Nodes ──────────────────────────────────────────────────────────────────────


async def _taxonomy(rt: Runtime) -> list[tuple[str, str, list[str]]]:
    return [
        tuple(r) for r in (await rt.db.execute(select(Skill.slug, Skill.name, Skill.aliases))).all()
    ]


async def parse(state: DiscoveryState, rt: Runtime) -> dict:
    text = clean(state.request, 300)
    taxonomy = await _taxonomy(rt)
    rules = parse_request(text, taxonomy)
    signals = injection_signals(text)
    if signals:
        rt.note(source="rules", signals=signals)
        return {"filters": rules, "parse_source": "rules", "signals": signals}
    out = await rt.llm(
        DISCOVERY_PARSE,
        untrusted("search_request", text, limit=300),
        ParseOut,
        temperature=0.0,
        max_output_tokens=300,
    )
    if out is None:
        rt.note(source="rules", skills=len(rules.skills))
        return {"filters": rules, "parse_source": "rules"}
    merged, dropped = merge_model_parse(text, rules, out, taxonomy)
    rt.note(source="llm", skills=len(merged.skills), dropped=dropped)
    return {"filters": merged, "parse_source": "llm"}


def _args(f: FiltersOut) -> dict:
    return {
        "kind": f.kind,
        "keywords": f.keywords,
        "skills": f.skill_slugs,
        "workplace": f.workplace,
        "location": f.location,
        "min_salary": f.min_salary,
        "min_budget": f.min_budget,
        "seniority": f.seniority,
    }


def _pay(x) -> str | None:
    if x.pay_min is None and x.pay_max is None:
        return None
    cur = x.currency or ""
    lo = f"{x.pay_min:,.0f}" if x.pay_min is not None else None
    hi = f"{x.pay_max:,.0f}" if x.pay_max is not None else None
    rng = f"{lo} – {hi}" if lo and hi else (f"from {lo}" if lo else f"up to {hi}")
    unit = {
        "year": "/year",
        "month": "/month",
        "week": "/week",
        "day": "/day",
        "hour": "/hour",
        "hourly": "/hour",
        "fixed": " fixed",
    }.get(x.pay_period or "", "")
    return f"{cur} {rng}{unit}".strip()


async def search(state: DiscoveryState, rt: Runtime) -> dict:
    f = state.filters
    items = await rt.call_tool(SEARCH_LISTINGS.name, _args(f), allowed={SEARCH_LISTINGS.name})
    relaxed = False
    if not items and (f.seniority or f.location or f.min_salary or f.min_budget):
        # Nothing matched every filter: retry once with only the skills, keywords and workplace,
        # and say so to the user.
        loose = f.model_copy(
            update={"seniority": None, "location": None, "min_salary": None, "min_budget": None}
        )
        items = await rt.call_tool(
            SEARCH_LISTINGS.name, _args(loose), allowed={SEARCH_LISTINGS.name}
        )
        relaxed = bool(items)
    wanted = set(f.skill_slugs)
    results = []
    for x in items:
        results.append(
            ResultOut(
                kind=x.kind,
                id=str(x.id),
                title=x.title,
                organization=x.organization,
                link=x.link,
                workplace=x.workplace,
                location=x.location,
                pay=_pay(x),
                fit_score=x.fit_score,
                fit_band=x.fit_band,
                fit_label=x.fit_label,
                matched=x.matched[:6],
                missing=x.missing[:6],
                requested_matched=[n for s, n in x.skills if s in wanted],
                saved=x.saved,
            )
        )
    rt.note(results=len(results), relaxed=relaxed)
    return {"results": results, "relaxed": relaxed}


async def rank(state: DiscoveryState, rt: Runtime) -> dict:
    ranked = sorted(
        state.results,
        key=lambda r: (-len(r.requested_matched), -(r.fit_score or 0), r.title.lower()),
    )[:12]
    counts = {
        "jobs": sum(r.kind == "job" for r in ranked),
        "partner": sum(r.kind == "partner" for r in ranked),
        "projects": sum(r.kind == "project" for r in ranked),
    }
    rt.note(**counts)
    return {"results": ranked, "counts": counts}


async def explain(state: DiscoveryState, rt: Runtime) -> dict:
    f = state.filters
    out = []
    for r in state.results:
        reasons = []
        if r.requested_matched:
            reasons.append("Asks for " + ", ".join(r.requested_matched[:4]) + ", as you requested")
        if f.workplace and r.workplace == f.workplace:
            reasons.append(
                {"remote": "Remote", "hybrid": "Hybrid", "onsite": "On-site"}[f.workplace]
            )
        elif r.workplace == "remote":
            reasons.append("Remote")
        if f.location and r.location and f.location.lower() in r.location.lower():
            reasons.append(f"Located in {r.location}")
        if r.pay and (f.min_salary or f.min_budget):
            reasons.append(f"Pay: {r.pay}")
        if r.fit_label:
            reasons.append(f"{r.fit_label} for your profile")
        if r.matched and not r.requested_matched:
            reasons.append("Matches your skills: " + ", ".join(r.matched[:3]))
        if r.kind == "partner":
            reasons.append("From an approved partner source")
        out.append(r.model_copy(update={"reasons": reasons[:4]}))
    rt.note(explained=len(out))
    return {"results": out}


def build():
    g = StateGraph(DiscoveryState)
    order = ["parse", "search", "rank", "explain"]
    fns = {"parse": parse, "search": search, "rank": rank, "explain": explain}
    for name, fn in fns.items():
        g.add_node(name, node(name, fn))
    g.add_edge(START, "parse")
    for a, b in zip(order, order[1:], strict=False):
        g.add_edge(a, b)
    g.add_edge("explain", END)
    return g.compile()


GRAPH = build()
NODES = ["parse", "search", "rank", "explain"]


def public(state: DiscoveryState) -> dict:
    return {
        "request": state.request,
        "notice": NOTICE,
        "filters": state.filters.model_dump(mode="json") if state.filters else None,
        "parse_source": state.parse_source,
        "flagged": bool(state.signals),
        "results": [r.model_dump() for r in state.results],
        "counts": state.counts,
        "relaxed": state.relaxed,
    }
