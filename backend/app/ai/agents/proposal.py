"""Proposal assistant: load_project → load_facts → match → draft → verify → estimate → propose ⏸
→ execute.

The freelancer picks an open project. The assistant drafts a proposal letter from the
freelancer's verified facts only (same hallucination check as the application copilot), lists
questions that would clarify the scope, and builds an estimate checklist from the listing (budget,
duration, deliverables, milestones, skills gap). It then proposes `submit_proposal` as a pending
approval and the run pauses.

Price and timeline are never decided by the assistant: the proposal carries the client's own
budget and duration as a starting point at most, and the approvals endpoint refuses to approve
until the freelancer restates both and confirms profile sharing. The approval re-enters the graph
at **execute**, which sends exactly what was approved.
"""

from __future__ import annotations

import re
import uuid
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.ai.agents.copilot import Check, Claim, FactOut, check_draft
from app.ai.agents.runtime import Runtime, node
from app.ai.facts import facts_block
from app.ai.prompts import PROPOSAL_DRAFT
from app.ai.safety import clean, injection_signals, untrusted
from app.ai.tools import GET_PROFILE_FACTS, GET_PROJECT, SUBMIT_PROPOSAL
from app.core.errors import AppError
from app.models import ApprovalStatus

WORKFLOW = "proposal_assistant"


class ProjectOut(BaseModel):
    id: uuid.UUID
    title: str
    organization: str
    budget_type: str
    budget_min: Decimal | None = None
    budget_max: Decimal | None = None
    currency: str
    duration_weeks: int | None = None
    skills: list[str] = []
    skill_slugs: list[str] = []


class MatchOut(BaseModel):
    matched: list[str] = []
    missing: list[str] = []


class ChecklistItem(BaseModel):
    label: str
    detail: str
    status: Literal["from_listing", "to_decide", "watch"]


class Terms(BaseModel):
    price: Decimal | None = None
    timeline_days: int | None = None
    basis: str


class ProposalState(BaseModel):
    project_id: uuid.UUID
    tone: Literal["professional", "warm", "concise"] = "professional"
    highlights: str | None = None
    project: ProjectOut | None = None
    project_description: str = ""
    facts: list[FactOut] = []
    match: MatchOut | None = None
    draft: str | None = None
    claims: list[Claim] = []
    draft_source: Literal["llm", "template"] | None = None
    scope_questions: list[str] = []
    check: Check = Check()
    checklist: list[ChecklistItem] = []
    suggested: Terms | None = None
    pending_approval_id: uuid.UUID | None = None
    decision: Literal["approve", "reject"] | None = None
    outcome: Literal["submitted", "rejected", "failed"] | None = None
    outcome_message: str | None = None
    proposal_id: uuid.UUID | None = None


class DraftOut(BaseModel):
    paragraphs: list[str] = Field(min_length=1, max_length=5)
    claims: list[Claim] = Field(default_factory=list, max_length=20)
    scope_questions: list[str] = Field(default_factory=list, max_length=8)


# ── Nodes ──────────────────────────────────────────────────────────────────────


async def load_project(state: ProposalState, rt: Runtime) -> dict:
    p = await rt.call_tool(
        GET_PROJECT.name, {"project_id": state.project_id}, allowed={GET_PROJECT.name}
    )
    rt.note(skills=len(p.skills), budget_type=p.budget_type)
    return {
        "project": ProjectOut(
            id=p.id,
            title=p.title,
            organization=p.organization,
            budget_type=p.budget_type,
            budget_min=p.budget_min,
            budget_max=p.budget_max,
            currency=p.currency,
            duration_weeks=p.duration_weeks,
            skills=[n for _s, n in p.skills],
            skill_slugs=[s for s, _n in p.skills],
        ),
        "project_description": p.description[:6000],
    }


async def load_facts(state: ProposalState, rt: Runtime) -> dict:
    facts = await rt.call_tool(GET_PROFILE_FACTS.name, {}, allowed={GET_PROFILE_FACTS.name})
    out = [FactOut(**f.__dict__) for f in facts if f.kind not in ("location", "workplace")]
    for i, f in enumerate(out, 1):
        f.id = f"F{i}"
    if state.highlights:
        out.append(
            FactOut(
                id=f"F{len(out) + 1}",
                kind="highlight",
                text=clean(state.highlights, 600),
                source="you, for this proposal",
            )
        )
    rt.note(facts=len(out))
    return {"facts": out}


async def match(state: ProposalState, rt: Runtime) -> dict:
    have = {f.skill_slug for f in state.facts if f.skill_slug}
    p = state.project
    pairs = list(zip(p.skill_slugs, p.skills, strict=False))
    m = MatchOut(
        matched=[n for s, n in pairs if s in have],
        missing=[n for s, n in pairs if s not in have],
    )
    rt.note(matched=len(m.matched), missing=len(m.missing))
    return {"match": m}


def template_letter(state: ProposalState) -> tuple[str, list[Claim]]:
    p = state.project
    by_kind: dict[str, list[FactOut]] = {}
    for f in state.facts:
        by_kind.setdefault(f.kind, []).append(f)
    claims: list[Claim] = []
    p1 = f"I'd like to help with {p.title}."
    head = by_kind.get("headline", [])
    if head:
        s = f"I describe myself as: {head[0].text.removeprefix('Headline: ').strip()}."
        p1 += " " + s
        claims.append(Claim(sentence=s, fact_ids=[head[0].id]))
    parts: list[str] = []
    req = set(p.skill_slugs)
    matched = [f for f in by_kind.get("skill", []) if f.skill_slug in req]
    if matched:
        names = [f.text.removeprefix("Skill: ") for f in matched[:4]]
        s = "My profile covers the skills this project needs: " + ", ".join(names) + "."
        parts.append(s)
        claims.append(Claim(sentence=s, fact_ids=[f.id for f in matched[:4]]))
    exp = by_kind.get("experience", [])
    if exp:
        s = f"Most recently I worked as {exp[0].text.split(':')[0]}."
        parts.append(s)
        claims.append(Claim(sentence=s, fact_ids=[exp[0].id]))
    hl = by_kind.get("highlight", [])
    if hl:
        s = hl[0].text if hl[0].text.endswith(".") else hl[0].text + "."
        parts.append(s)
        claims.append(Claim(sentence=s, fact_ids=[hl[0].id]))
    p3 = (
        "Before confirming the details, I'd like to agree on a few points about the scope. "
        "Once we have, I can share a short plan with milestones. Thank you for considering my "
        "proposal."
    )
    return "\n\n".join([p1, " ".join(parts) or "I'm interested in this project.", p3]), claims


_HAS = {
    "deadline": re.compile(r"\b(deadline|by (the )?(end|mid)|launch|due|weeks?|date)\b", re.I),
    "brief": re.compile(
        r"\b(design|mock-?ups?|figma|spec|brief|wireframe|example|reference)\b", re.I
    ),
    "acceptance": re.compile(
        r"\b(accept\w*|done when|definition of done|criteria|sign-?off)\b", re.I
    ),
    "access": re.compile(r"\b(access|credentials|repository|repo|account|hosting|server)\b", re.I),
    "deliverables": re.compile(
        r"\b(deliverables?|deliver|you will (build|create|write|design))\b", re.I
    ),
}


def rule_scope_questions(state: ProposalState) -> list[str]:
    d = state.project_description
    out = []
    if not _HAS["acceptance"].search(d):
        out.append("How will you decide the work is finished: what does 'done' look like?")
    if not _HAS["brief"].search(d):
        out.append("Is there a written brief, design or example I can work from?")
    if not _HAS["deadline"].search(d) and not state.project.duration_weeks:
        out.append("Is there a fixed deadline or launch date?")
    if not _HAS["access"].search(d):
        out.append("Which accounts, systems or files will I need access to?")
    out.append("How many rounds of revisions do you expect to be included?")
    if state.project.budget_type == "hourly":
        out.append("Roughly how many hours a week do you expect this to take?")
    return out[:5]


async def draft(state: ProposalState, rt: Runtime) -> dict:
    p = state.project
    content = (
        f"Project: {p.title} for {p.organization}\n"
        f"Skills: {', '.join(p.skills) or 'not listed'}\n"
        "Project description:\n"
        + untrusted("project_description", state.project_description, limit=3000)
        + "\n\nVerified facts about the freelancer:\n"
        + untrusted("freelancer_facts", facts_block(state.facts), limit=5000)
    )
    out = await rt.llm(
        PROPOSAL_DRAFT,
        content,
        DraftOut,
        system_vars={"tone": state.tone},
        temperature=0.4,
        max_output_tokens=1000,
    )
    if out is None:
        text, claims = template_letter(state)
        rt.note(source="template")
        return {
            "draft": text,
            "claims": claims,
            "draft_source": "template",
            "scope_questions": rule_scope_questions(state),
        }
    text = "\n\n".join(clean(x, 1500).strip() for x in out.paragraphs if x.strip())
    questions = []
    for q in out.scope_questions:
        q = clean(q, 200).strip()
        if len(q) >= 10 and not injection_signals(q):
            questions.append(q if q.endswith("?") else q + "?")
    rt.note(source="llm", words=len(text.split()), questions=len(questions))
    return {
        "draft": text,
        "claims": out.claims,
        "draft_source": "llm",
        "scope_questions": questions[:6] or rule_scope_questions(state),
    }


async def verify(state: ProposalState, rt: Runtime) -> dict:
    required = list(zip(state.project.skill_slugs, state.project.skills, strict=False))
    check = await check_draft(rt.db, state.draft or "", state.claims, state.facts, required)
    rt.note(issues=check.issues, uncovered=len(check.uncovered_requirements))
    return {"check": check}


def _money(v: Decimal | None, currency: str) -> str:
    return f"{currency} {v:,.0f}" if v is not None else "not stated"


def suggested_terms(p: ProjectOut) -> Terms:
    """A starting point taken only from the client's listing; the freelancer sets the real terms."""
    lo, hi = p.budget_min, p.budget_max
    price = None
    if lo is not None and hi is not None:
        price = ((lo + hi) / 2).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    elif lo is not None or hi is not None:
        price = lo if lo is not None else hi
    days = p.duration_weeks * 7 if p.duration_weeks else None
    unit = "per hour" if p.budget_type == "hourly" else "fixed price"
    if price is None and days is None:
        basis = "The client didn't state a budget or duration. Set your own price and timeline."
    else:
        basis = (
            f"Taken from the client's listing ({unit}"
            + (f", {p.duration_weeks} weeks" if p.duration_weeks else "")
            + "). It's a starting point only: set the price and timeline that fit your estimate."
        )
    return Terms(price=price, timeline_days=days, basis=basis)


async def estimate(state: ProposalState, rt: Runtime) -> dict:
    p = state.project
    d = state.project_description
    items: list[ChecklistItem] = []
    unit = "hourly rate" if p.budget_type == "hourly" else "fixed budget"
    if p.budget_min is None and p.budget_max is None:
        items.append(
            ChecklistItem(label="Budget", detail="The client didn't state one.", status="to_decide")
        )
    else:
        items.append(
            ChecklistItem(
                label="Budget",
                detail=f"Client's {unit}: {_money(p.budget_min, p.currency)} – "
                f"{_money(p.budget_max, p.currency)}.",
                status="from_listing",
            )
        )
    items.append(
        ChecklistItem(
            label="Duration",
            detail=f"Client expects about {p.duration_weeks} weeks."
            if p.duration_weeks
            else "No duration stated: agree a timeline before you start.",
            status="from_listing" if p.duration_weeks else "to_decide",
        )
    )
    items.append(
        ChecklistItem(
            label="Deliverables",
            detail="The listing names deliverables: estimate each one separately."
            if _HAS["deliverables"].search(d)
            else "Deliverables aren't spelled out: list what you'll hand over in your proposal.",
            status="from_listing" if _HAS["deliverables"].search(d) else "to_decide",
        )
    )
    if (p.duration_weeks or 0) >= 3 or (p.budget_max or 0) >= 1000:
        items.append(
            ChecklistItem(
                label="Milestones",
                detail="Consider splitting the work into 2-4 milestones with a payment each.",
                status="to_decide",
            )
        )
    items.append(
        ChecklistItem(
            label="Revisions",
            detail="Say how many revision rounds your price includes.",
            status="to_decide",
        )
    )
    if state.match and state.match.missing:
        items.append(
            ChecklistItem(
                label="Skills gap",
                detail="Not on your profile: "
                + ", ".join(state.match.missing[:4])
                + ". Allow learning time or say how you'd cover it.",
                status="watch",
            )
        )
    if state.check.issues:
        items.append(
            ChecklistItem(
                label="Draft review",
                detail=f"{state.check.issues} point(s) in the draft need your review before sending.",
                status="watch",
            )
        )
    terms = suggested_terms(p)
    rt.note(items=len(items), suggested_price=terms.price is not None)
    return {"checklist": items, "suggested": terms}


async def propose(state: ProposalState, rt: Runtime) -> dict:
    payload = SUBMIT_PROPOSAL.input(
        project_id=state.project_id,
        cover_letter=state.draft or "",
        price=state.suggested.price if state.suggested else None,
        timeline_days=state.suggested.timeline_days if state.suggested else None,
    )
    approval = await rt.propose(
        SUBMIT_PROPOSAL.name,
        payload,
        summary=f"Send a proposal for {state.project.title} to {state.project.organization}",
    )
    return {"pending_approval_id": approval.id}


async def execute(state: ProposalState, rt: Runtime) -> dict:
    a = rt.approval
    if a is None or a.id != state.pending_approval_id:
        rt.note(error="no matching approval")
        return {"outcome": "failed", "outcome_message": "This approval doesn't match the draft."}
    if a.status == ApprovalStatus.REJECTED:
        rt.note(decision="rejected")
        return {"outcome": "rejected", "pending_approval_id": None}
    try:
        prop = await rt.call_tool(SUBMIT_PROPOSAL.name, a.payload, allowed={SUBMIT_PROPOSAL.name})
    except AppError as exc:
        await rt.close_approval(ApprovalStatus.FAILED, error=exc.message)
        rt.note(decision="approved", result="refused", code=exc.code)
        return {"outcome": "failed", "outcome_message": exc.message, "pending_approval_id": None}
    await rt.close_approval(ApprovalStatus.EXECUTED, result={"proposal_id": str(prop.id)})
    rt.note(decision="approved", result="submitted")
    return {
        "outcome": "submitted",
        "proposal_id": prop.id,
        "draft": a.payload.get("cover_letter"),
        "pending_approval_id": None,
    }


def _route(state: ProposalState) -> str:
    return "execute" if state.decision else "load_project"


ORDER = ["load_project", "load_facts", "match", "draft", "verify", "estimate", "propose"]


def build():
    g = StateGraph(ProposalState)
    fns = {
        "load_project": load_project,
        "load_facts": load_facts,
        "match": match,
        "draft": draft,
        "verify": verify,
        "estimate": estimate,
        "propose": propose,
        "execute": execute,
    }
    for name, fn in fns.items():
        g.add_node(name, node(name, fn))
    g.add_conditional_edges(START, _route, {"execute": "execute", "load_project": "load_project"})
    for a, b in zip(ORDER, ORDER[1:], strict=False):
        g.add_edge(a, b)
    g.add_edge("propose", END)
    g.add_edge("execute", END)
    return g.compile()


GRAPH = build()
NODES = [*ORDER, "execute"]


def public(state: ProposalState) -> dict:
    return {
        "project": state.project.model_dump(mode="json") if state.project else None,
        "match": state.match.model_dump() if state.match else None,
        "facts": [f.model_dump() for f in state.facts],
        "draft": state.draft,
        "draft_source": state.draft_source,
        "claims": [c.model_dump() for c in state.claims],
        "check": state.check.model_dump(),
        "scope_questions": state.scope_questions,
        "checklist": [c.model_dump() for c in state.checklist],
        "suggested": state.suggested.model_dump(mode="json") if state.suggested else None,
        "outcome": state.outcome,
        "outcome_message": state.outcome_message,
        "proposal_id": str(state.proposal_id) if state.proposal_id else None,
    }
