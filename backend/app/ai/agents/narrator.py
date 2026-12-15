"""Analytics narrator: load_metrics → narrate → verify.

Explains aggregated metrics in plain language: the hiring funnel of one workspace (hiring roles)
or platform totals (staff). **load_metrics** reads counts, shares and medians only, through tools
that check the caller's role. **narrate** asks a model for 3-5 bullets, or writes them from
templates without one. **verify** extracts every number from each bullet and drops bullets with a
number that isn't one of the metric values (the model may not do arithmetic or invent trends);
if fewer than two bullets survive, the template bullets are used instead.
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Literal

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.ai.agents.runtime import Runtime, node
from app.ai.prompts import NARRATOR_SUMMARY
from app.ai.safety import clean, injection_signals
from app.ai.tools import HIRING_METRICS, PLATFORM_METRICS

WORKFLOW = "analytics_narrator"
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?%?")
NOTICE = "Based on aggregated counts only. Numbers are checked against the data before display."


class MetricOut(BaseModel):
    key: str
    label: str
    value: float
    unit: str
    group: str
    text: str


class NarratorState(BaseModel):
    scope: Literal["hiring", "platform"]
    organization_id: uuid.UUID | None = None
    metrics: list[MetricOut] = []
    bullets: list[str] = []
    source: Literal["llm", "template"] | None = None
    dropped: list[str] = []
    thin: bool = False
    questions: list[str] = []


class BulletsOut(BaseModel):
    bullets: list[str] = Field(min_length=1, max_length=6)


def allowed_numbers(metrics: list[MetricOut]) -> tuple[set[str], set[str]]:
    """Numbers a bullet may quote: (plain numbers, percentages). A percentage must be one of the
    percent metrics; a count that happens to share its digits doesn't make "10%" true."""
    plain: set[str] = set()
    percents: set[str] = set()
    for m in metrics:
        v = m.value
        forms = {m.text.rstrip("%"), f"{v:g}", f"{v:,.0f}", f"{v:.0f}"}
        if not float(v).is_integer():
            forms = {m.text.rstrip("%"), f"{v:g}", f"{v:.1f}", f"{v:,.1f}"}
        forms = {f.replace(",", "") for f in forms}
        plain |= forms
        if m.unit == "percent":
            percents |= forms
        # Numbers that are part of a metric's own label ("last 30 days") are data too.
        plain |= {n.replace(",", "").rstrip("%") for n in _NUM.findall(m.label)}
    return plain, percents


def unverified(bullet: str, allowed: tuple[set[str], set[str]]) -> list[str]:
    plain, percents = allowed
    bad = []
    for raw in _NUM.findall(bullet):
        n = raw.replace(",", "").rstrip(".")
        if n.endswith("%"):
            if n.rstrip("%") not in percents:
                bad.append(raw)
        elif n not in plain:
            bad.append(raw)
    return bad


def _m(metrics: list[MetricOut], key: str) -> MetricOut | None:
    return next((m for m in metrics if m.key == key), None)


def template_bullets(scope: str, metrics: list[MetricOut]) -> list[str]:
    g = {m.key: m for m in metrics}
    out: list[str] = []
    a, b = g.get("applications_30d"), g.get("applications_prev_30d")
    if a and b:
        trend = (
            "up from"
            if a.value > b.value
            else ("down from" if a.value < b.value else "the same as")
        )
        out.append(
            f"Applications in the last 30 days: {a.text}, {trend} {b.text} in the 30 days before."
        )
    if scope == "hiring":
        if (r := g.get("reviewed_pct")) and (t := g.get("applications_90d")):
            out.append(
                f"{r.text} of the {t.text} applications from the last 90 days have been reviewed."
            )
        if w := g.get("stage_applied"):
            out.append(
                f"{w.text} applications are still waiting at Applied: reviewing them keeps candidates engaged."
            )
        if s := g.get("shortlist_pct"):
            out.append(f"{s.text} of applicants reached the shortlist or a later stage.")
        if d := g.get("median_days_to_review"):
            out.append(f"Median time to a first review is {d.text} days.")
        if j := g.get("top_job_1"):
            out.append(f"Most applicants: {j.label.removeprefix('Applicants: ')} ({j.text}).")
    else:
        if (u := g.get("new_users_30d")) and (p := g.get("new_users_prev_30d")):
            out.append(
                f"New accounts: {u.text} in the last 30 days ({p.text} in the 30 days before)."
            )
        supply = [g.get(k) for k in ("live_jobs", "partner_listings", "open_projects")]
        if all(supply):
            out.append(
                f"Supply now: {supply[0].text} live jobs, {supply[1].text} partner listings and "
                f"{supply[2].text} open projects."
            )
        if (r := g.get("open_reports")) and (q := g.get("pending_review")):
            out.append(
                f"Trust queue: {r.text} open reports and {q.text} listings waiting for review."
            )
        if s := g.get("top_skill_1"):
            out.append(
                f"Most requested skill: {s.label.removeprefix('Live jobs asking for ')} ({s.text} live jobs)."
            )
    return out[:5]


def follow_up_questions(scope: str, metrics: list[MetricOut]) -> list[str]:
    """Questions worth asking next, chosen by rules from the same metrics."""
    g = {m.key: m.value for m in metrics}
    out: list[str] = []
    if g.get("applications_30d", 0) < g.get("applications_prev_30d", 0):
        out.append("Which jobs drew fewer applicants than the month before, and what changed?")
    if scope == "hiring":
        if g.get("stage_applied", 0) > 0:
            out.append("Which applications have waited longest without a first review?")
        if g.get("reviewed_pct", 100) < 50:
            out.append("What is slowing down first reviews, and who could share them?")
        if g.get("median_days_to_review", 0) > 7:
            out.append("Could a weekly review slot bring the time to first review down?")
    else:
        if g.get("open_reports", 0) > 0:
            out.append("Which open reports have waited longest for a moderator?")
        if g.get("pending_review", 0) > 0:
            out.append("Are listings waiting for review caught by the same automatic checks?")
        if g.get("open_projects", 0) < g.get("live_jobs", 0) / 4:
            out.append("Is freelance supply keeping up with demand from clients?")
    return out[:3]


async def load_metrics(state: NarratorState, rt: Runtime) -> dict:
    if state.scope == "hiring":
        rows = await rt.call_tool(
            HIRING_METRICS.name,
            {"organization_id": state.organization_id},
            allowed={HIRING_METRICS.name},
        )
    else:
        rows = await rt.call_tool(PLATFORM_METRICS.name, {}, allowed={PLATFORM_METRICS.name})
    metrics = [
        MetricOut(
            key=m.key, label=m.label, value=float(m.value), unit=m.unit, group=m.group, text=m.text
        )
        for m in rows
    ]
    base = _m(metrics, "applications_90d") or _m(metrics, "applications_30d")
    thin = state.scope == "hiring" and (base is None or base.value < 3)
    rt.note(metrics=len(metrics), thin=thin)
    return {"metrics": metrics, "thin": thin}


async def narrate(state: NarratorState, rt: Runtime) -> dict:
    if state.thin:
        rt.note(source="template", reason="thin data")
        bullets = template_bullets(state.scope, state.metrics)
        bullets.append("There isn't much data yet, so trends may change quickly.")
        return {"bullets": bullets, "source": "template"}
    data = [{"label": m.label, "value": m.text} for m in state.metrics]
    out = await rt.llm(
        NARRATOR_SUMMARY,
        "Metrics (JSON):\n" + json.dumps(data, ensure_ascii=False),
        BulletsOut,
        system_vars={"audience": "a hiring team" if state.scope == "hiring" else "platform staff"},
        temperature=0.2,
        max_output_tokens=500,
    )
    if out is None:
        rt.note(source="template")
        return {"bullets": template_bullets(state.scope, state.metrics), "source": "template"}
    rt.note(source="llm", bullets=len(out.bullets))
    return {"bullets": [clean(b, 300).strip() for b in out.bullets if b.strip()], "source": "llm"}


async def verify(state: NarratorState, rt: Runtime) -> dict:
    allowed = allowed_numbers(state.metrics)
    kept, dropped = [], []
    for b in state.bullets:
        if unverified(b, allowed) or injection_signals(b):
            dropped.append(b)
        else:
            kept.append(b)
    source = state.source
    if state.source == "llm" and len(kept) < 2:
        kept, source = template_bullets(state.scope, state.metrics), "template"
    questions = follow_up_questions(state.scope, state.metrics)
    rt.note(kept=len(kept), dropped=len(dropped), source=source, questions=len(questions))
    return {"bullets": kept, "dropped": dropped, "source": source, "questions": questions}


def build():
    g = StateGraph(NarratorState)
    order = ["load_metrics", "narrate", "verify"]
    for name, fn in (("load_metrics", load_metrics), ("narrate", narrate), ("verify", verify)):
        g.add_node(name, node(name, fn))
    g.add_edge(START, "load_metrics")
    for a, b in zip(order, order[1:], strict=False):
        g.add_edge(a, b)
    g.add_edge("verify", END)
    return g.compile()


GRAPH = build()
NODES = ["load_metrics", "narrate", "verify"]


def public(state: NarratorState) -> dict:
    return {
        "scope": state.scope,
        "notice": NOTICE,
        "metrics": [m.model_dump() for m in state.metrics],
        "bullets": state.bullets,
        "source": state.source,
        "dropped": len(state.dropped),
        "thin": state.thin,
        "questions": state.questions,
    }
