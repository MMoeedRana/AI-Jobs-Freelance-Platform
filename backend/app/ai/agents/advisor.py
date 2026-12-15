"""Career assistant (RAG): guard → plan → retrieve → answer → verify.

- **guard** screens the question (length, injection signals, account-specific topics that only a
  person can resolve).
- **plan** lets the model choose 1–3 read-only searches from an allowlist; without a model, a
  fixed plan searches every source the user selected.
- **retrieve** runs the searches through the tool gateway (scope enforced in SQL).
- **answer** writes a grounded answer citing passages [S1]…; without a model it returns the most
  relevant passages verbatim (extractive mode).
- **verify** removes citations to passages that were not retrieved; an answer left with no valid
  citation is replaced by the extractive answer, so nothing uncited reaches the user.
"""

from __future__ import annotations

import re
from typing import Literal

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.ai.agents.runtime import Runtime, ToolDenied, node
from app.ai.prompts import ADVISOR_ANSWER, ADVISOR_PLAN
from app.ai.rag.retrieve import Passage
from app.ai.safety import clean, injection_signals, untrusted
from app.ai.tools import SEARCH_ALL, SEARCH_GUIDES, SEARCH_HELP, SEARCH_MINE
from app.ai.types import ChatMessage

WORKFLOW = "career_assistant"
SOURCE_TOOLS = {
    "help": SEARCH_HELP.name,
    "guides": SEARCH_GUIDES.name,
    "mine": SEARCH_MINE.name,
}
_CITE = re.compile(r"\[S(\d+)\]")
_HUMAN = re.compile(
    r"\b(refund|charge[ds]?|billing|invoice|locked out|account (is )?(locked|suspended|banned|"
    r"hacked|compromised)|delete my account|close my account|dispute|chargeback|lawsuit|sue|"
    r"police|threat(en)?|harass(ed|ing)?|stalk|appeal)\b",
    re.I,
)


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=2000)


class PlannedCall(BaseModel):
    tool: str
    query: str
    sources: list[str] = []  # search_knowledge only


class PassageOut(BaseModel):
    id: str  # S1…
    chunk_id: str
    source_type: str
    title: str
    section: str
    link: str | None
    content: str
    flagged: bool = False


class AdvisorState(BaseModel):
    question: str
    history: list[Turn] = []
    sources: list[Literal["help", "guides", "mine"]] = ["help", "guides"]
    input_signals: list[str] = []
    needs_human: bool = False
    plan: list[PlannedCall] = []
    plan_source: Literal["model", "rules"] | None = None
    passages: list[PassageOut] = []
    answer: str | None = None
    citations: list[str] = []
    insufficient_evidence: bool = False
    answer_mode: Literal["llm", "extractive"] | None = None
    removed_citations: int = 0


# ── Model output schemas ───────────────────────────────────────────────────────


class PlanOut(BaseModel):
    calls: list[PlannedCall] = Field(default_factory=list, max_length=5)
    needs_human: bool = False


class AnswerOut(BaseModel):
    answer: str = Field(max_length=2500)
    citations: list[str] = Field(default_factory=list)
    insufficient_evidence: bool = False
    needs_human: bool = False


# ── Nodes ──────────────────────────────────────────────────────────────────────


def _allowed(state: AdvisorState) -> set[str]:
    return {SOURCE_TOOLS[s] for s in state.sources} | {SEARCH_ALL.name}


async def guard(state: AdvisorState, rt: Runtime) -> dict:
    question = clean(state.question, 800).strip()
    signals = injection_signals(question)
    needs_human = bool(_HUMAN.search(question))
    rt.note(question_chars=len(question), signals=signals, needs_human=needs_human)
    return {"question": question, "input_signals": signals, "needs_human": needs_human}


async def plan(state: AdvisorState, rt: Runtime) -> dict:
    allowed = _allowed(state)
    tools_text = "\n".join(
        f"- {t.name}: {t.description}"
        for t in (SEARCH_HELP, SEARCH_GUIDES, SEARCH_MINE)
        if t.name in allowed
    )
    out = await rt.llm(
        ADVISOR_PLAN,
        "Question:\n" + untrusted("user_question", state.question, limit=800),
        PlanOut,
        system_vars={"tools": tools_text},
        max_output_tokens=300,
    )
    calls: list[PlannedCall] = []
    dropped = 0
    if out:
        for c in out.calls:
            q = clean(c.query, 200).strip()
            if c.tool in allowed and len(q) >= 2 and len(calls) < 3:
                calls.append(PlannedCall(tool=c.tool, query=q, sources=c.sources[:3]))
            else:
                dropped += 1
    source: Literal["model", "rules"] = "model" if calls else "rules"
    if not calls:  # no model, or nothing usable: one ranked search over the selected sources
        calls = [
            PlannedCall(tool=SEARCH_ALL.name, query=state.question[:200], sources=state.sources)
        ]
    rt.note(plan_source=source, calls=[c.tool for c in calls], dropped=dropped)
    return {
        "plan": calls,
        "plan_source": source,
        "needs_human": state.needs_human or bool(out and out.needs_human),
    }


async def retrieve(state: AdvisorState, rt: Runtime) -> dict:
    found: dict[str, Passage] = {}
    for call in state.plan:
        try:
            args: dict = {"query": call.query}
            if call.tool == SEARCH_ALL.name:  # never wider than what the user selected
                args["sources"] = [x for x in call.sources if x in state.sources] or state.sources
            for p in await rt.call_tool(call.tool, args, allowed=_allowed(state)):
                prev = found.get(str(p.chunk_id))
                if prev is None or p.score > prev.score:
                    found[str(p.chunk_id)] = p
        except ToolDenied:
            continue
    ranked = sorted(found.values(), key=lambda p: -p.score)[:6]
    passages = [
        PassageOut(
            id=f"S{i}",
            chunk_id=str(p.chunk_id),
            source_type=p.source_type,
            title=p.title,
            section=p.section,
            link=p.link,
            content=p.content,
            flagged=bool(p.signals),
        )
        for i, p in enumerate(ranked, 1)
    ]
    rt.note(passages=len(passages), flagged=sum(p.flagged for p in passages))
    return {"passages": passages}


def extractive(passages: list[PassageOut], n: int = 2) -> tuple[str, list[str]]:
    usable = [p for p in passages if not p.flagged][:n] or passages[:n]
    parts = []
    for p in usable:
        sentences = re.split(r"(?<=[.!?])\s+", p.content.replace("\n", " ").strip())
        parts.append(" ".join(sentences[:2]) + f" [{p.id}]")
    return "\n\n".join(parts), [p.id for p in usable]


async def answer(state: AdvisorState, rt: Runtime) -> dict:
    if not state.passages:
        rt.note(mode="no_sources")
        return {
            "answer": "I couldn't find this in Nuvra's help centre or guides, so I won't guess.",
            "citations": [],
            "insufficient_evidence": True,
            "answer_mode": "extractive",
        }
    sources = "\n\n".join(
        f"[{p.id}] {p.section}\n" + untrusted(p.source_type, p.content, limit=1500)
        for p in state.passages
    )
    history = [ChatMessage(role=t.role, content=clean(t.content, 1200)) for t in state.history[-4:]]
    out = await rt.llm(
        ADVISOR_ANSWER,
        f"Sources:\n{sources}\n\nQuestion:\n"
        + untrusted("user_question", state.question, limit=800),
        AnswerOut,
        history=history,
        max_output_tokens=700,
    )
    if out is None:
        text, cites = extractive(state.passages)
        rt.note(mode="extractive")
        return {"answer": text, "citations": cites, "answer_mode": "extractive"}
    rt.note(mode="llm", insufficient=out.insufficient_evidence)
    return {
        "answer": clean(out.answer, 2500).strip(),
        "citations": out.citations,
        "insufficient_evidence": out.insufficient_evidence,
        "needs_human": state.needs_human or out.needs_human,
        "answer_mode": "llm",
    }


async def verify(state: AdvisorState, rt: Runtime) -> dict:
    valid = {p.id for p in state.passages}
    text = state.answer or ""
    removed = 0

    def keep(m: re.Match) -> str:
        nonlocal removed
        if f"S{m.group(1)}" in valid:
            return m.group(0)
        removed += 1
        return ""

    text = re.sub(r"\s+([.,;:])", r"\1", _CITE.sub(keep, text)).strip()
    cited = []
    for m in _CITE.finditer(text):
        if f"S{m.group(1)}" not in cited:
            cited.append(f"S{m.group(1)}")
    update: dict = {"answer": text, "citations": cited, "removed_citations": removed}
    if state.answer_mode == "llm" and not cited and not state.insufficient_evidence:
        # A model answer with no valid citation is not shown: fall back to the sources.
        fallback, cites = extractive(state.passages)
        update |= {"answer": fallback, "citations": cites, "answer_mode": "extractive"}
        rt.note(replaced_uncited_answer=True)
    rt.note(citations=len(update["citations"]), removed_citations=removed)
    return update


def build():
    g = StateGraph(AdvisorState)
    for name, fn in (
        ("guard", guard),
        ("plan", plan),
        ("retrieve", retrieve),
        ("answer", answer),
        ("verify", verify),
    ):
        g.add_node(name, node(name, fn))
    g.add_edge(START, "guard")
    g.add_edge("guard", "plan")
    g.add_edge("plan", "retrieve")
    g.add_edge("retrieve", "answer")
    g.add_edge("answer", "verify")
    g.add_edge("verify", END)
    return g.compile()


GRAPH = build()
NODES = ["guard", "plan", "retrieve", "answer", "verify"]


def public(state: AdvisorState) -> dict:
    cited = set(state.citations)
    return {
        "answer": state.answer,
        "mode": state.answer_mode,
        "insufficient_evidence": state.insufficient_evidence,
        "needs_human": state.needs_human,
        "citations": [p.model_dump() for p in state.passages if p.id in cited],
        "sources": [p.model_dump(exclude={"content"}) for p in state.passages],
    }
