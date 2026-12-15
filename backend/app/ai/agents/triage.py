"""Trust & safety triage (staff only): collect → prioritise. No write tools.

**collect** reads the moderation queue through a staff-only tool (open reports grouped by what was
reported, plus listings waiting for review). **prioritise** keeps the transparent scores from
`app.services.triage`: each item lists the signals behind its score, with fixed weights, and what
a moderator should check. Ordering is a suggestion; moderators approve, reject, action or dismiss
in the moderation screens as before, and the assistant can't do any of that.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from app.ai.agents.runtime import Runtime, node
from app.ai.tools import MODERATION_QUEUE

WORKFLOW = "safety_triage"
NOTICE = "Suggested order only. Moderators make every decision in the moderation screens."


class SignalOut(BaseModel):
    code: str
    label: str
    weight: int
    detail: str


class ItemOut(BaseModel):
    kind: str
    id: uuid.UUID
    title: str
    source: str
    waiting_since: datetime
    reports: int = 0
    reporters: int = 0
    reasons: list[str] = []
    score: int
    band: str
    signals: list[SignalOut] = []
    checks: list[str] = []
    summary: str = ""


class TriageState(BaseModel):
    items: list[ItemOut] = []
    counts: dict[str, int] = {}


async def collect(state: TriageState, rt: Runtime) -> dict:
    items = await rt.call_tool(MODERATION_QUEUE.name, {}, allowed={MODERATION_QUEUE.name})
    out = [
        ItemOut(
            kind=i.kind,
            id=i.id,
            title=i.title,
            source=i.source,
            waiting_since=i.waiting_since,
            reports=i.reports,
            reporters=i.reporters,
            reasons=i.reasons,
            score=i.score,
            band=i.band,
            signals=[SignalOut(**s.__dict__) for s in i.signals],
            checks=i.checks,
        )
        for i in items
    ]
    rt.note(items=len(out))
    return {"items": out}


async def prioritise(state: TriageState, rt: Runtime) -> dict:
    items = []
    for i in sorted(state.items, key=lambda x: (-x.score, x.waiting_since)):
        top = [s.label for s in i.signals[:2]]
        summary = (
            f"Score {i.score}: " + "; ".join(top) + "."
            if top
            else f"Score {i.score}: no risk signals found; review in order."
        )
        items.append(i.model_copy(update={"summary": summary}))
    counts = {b: sum(1 for i in items if i.band == b) for b in ("urgent", "high", "normal", "low")}
    rt.note(**counts)
    return {"items": items, "counts": counts}


def build():
    g = StateGraph(TriageState)
    g.add_node("collect", node("collect", collect))
    g.add_node("prioritise", node("prioritise", prioritise))
    g.add_edge(START, "collect")
    g.add_edge("collect", "prioritise")
    g.add_edge("prioritise", END)
    return g.compile()


GRAPH = build()
NODES = ["collect", "prioritise"]


def public(state: TriageState) -> dict:
    return {
        "notice": NOTICE,
        "items": [i.model_dump(mode="json") for i in state.items],
        "counts": state.counts,
    }
