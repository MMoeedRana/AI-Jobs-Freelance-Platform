"""Application copilot: load_job → load_facts → fit → draft → verify → propose ⏸ → execute.

The candidate picks a job; the copilot drafts a cover letter from the candidate's verified facts
only, checks the draft, and proposes `submit_application` as a pending approval. The run pauses.
Nothing is sent until the candidate approves (optionally after editing); the approval re-enters
the graph at **execute**, which calls the write tool with exactly the approved payload.

**verify** is the hallucination check:
- every claim must cite fact ids that exist;
- skills from the taxonomy named in the letter but absent from the profile are flagged;
- numbers in the letter that appear in no fact are flagged.
Without a model, **draft** builds a plain template from the same facts, so every sentence is
supported by construction.
"""

from __future__ import annotations

import re
import uuid
from typing import Literal

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.ai.agents.runtime import Runtime, node
from app.ai.facts import Fact, facts_block
from app.ai.prompts import COPILOT_LETTER
from app.ai.safety import clean, untrusted
from app.ai.tools import COMPUTE_FIT, GET_JOB, GET_PROFILE_FACTS, SUBMIT_APPLICATION
from app.core.errors import AppError
from app.models import ApprovalStatus, Skill

WORKFLOW = "application_copilot"
_NUM = re.compile(r"\b\d+(?:[.,]\d+)?%?")


class FactOut(BaseModel):
    id: str
    kind: str
    text: str
    source: str
    skill_slug: str | None = None


class JobOut(BaseModel):
    id: uuid.UUID
    title: str
    organization: str
    required: list[str] = []
    nice: list[str] = []
    required_slugs: list[str] = []
    workplace: str
    location: str | None = None


class FitOut(BaseModel):
    band: str
    band_label: str
    matched: list[str] = []
    missing: list[str] = []
    fallback: bool = False


class Claim(BaseModel):
    sentence: str = Field(max_length=600)
    fact_ids: list[str] = Field(default_factory=list, max_length=8)


class Check(BaseModel):
    unsupported_claims: list[str] = []
    unknown_fact_ids: list[str] = []
    unverified_skills: list[str] = []
    unverified_numbers: list[str] = []
    uncovered_requirements: list[str] = []

    @property
    def issues(self) -> int:
        return (
            len(self.unsupported_claims)
            + len(self.unknown_fact_ids)
            + len(self.unverified_skills)
            + len(self.unverified_numbers)
        )


class CopilotState(BaseModel):
    job_id: uuid.UUID
    resume_document_id: uuid.UUID | None = None
    tone: Literal["professional", "warm", "concise"] = "professional"
    highlights: str | None = None  # extra evidence the candidate typed for this draft
    job: JobOut | None = None
    job_description: str = ""  # the published listing text (untrusted when sent to a model)
    facts: list[FactOut] = []
    fit: FitOut | None = None
    draft: str | None = None
    claims: list[Claim] = []
    draft_source: Literal["llm", "template"] | None = None
    check: Check = Check()
    pending_approval_id: uuid.UUID | None = None
    # Set when resuming after the candidate's decision.
    decision: Literal["approve", "reject"] | None = None
    outcome: Literal["submitted", "rejected", "failed"] | None = None
    outcome_message: str | None = None
    application_id: uuid.UUID | None = None


class LetterOut(BaseModel):
    paragraphs: list[str] = Field(min_length=1, max_length=5)
    claims: list[Claim] = Field(default_factory=list, max_length=20)


# ── Nodes ──────────────────────────────────────────────────────────────────────


async def load_job(state: CopilotState, rt: Runtime) -> dict:
    brief = await rt.call_tool(GET_JOB.name, {"job_id": state.job_id}, allowed={GET_JOB.name})
    rt.note(required=len(brief.required))
    return {
        "job": JobOut(
            id=brief.id,
            title=brief.title,
            organization=brief.organization,
            required=[n for _s, n in brief.required],
            nice=[n for _s, n in brief.nice],
            required_slugs=[s for s, _n in brief.required],
            workplace=brief.workplace,
            location=brief.location,
        ),
        "job_description": brief.description[:6000],
    }


async def load_facts(state: CopilotState, rt: Runtime) -> dict:
    facts: list[Fact] = await rt.call_tool(
        GET_PROFILE_FACTS.name, {}, allowed={GET_PROFILE_FACTS.name}
    )
    out = [FactOut(**f.__dict__) for f in facts]
    if state.highlights:
        out.append(
            FactOut(
                id=f"F{len(out) + 1}",
                kind="highlight",
                text=clean(state.highlights, 600),
                source="you, for this draft",
            )
        )
    rt.note(facts=len(out))
    return {"facts": out}


async def fit(state: CopilotState, rt: Runtime) -> dict:
    f = await rt.call_tool(COMPUTE_FIT.name, {"job_id": state.job_id}, allowed={COMPUTE_FIT.name})
    if f is None:
        return {"fit": None}
    return {
        "fit": FitOut(
            band=f.band,
            band_label=f.band_label,
            matched=f.matched,
            missing=f.missing,
            fallback=f.fallback,
        )
    }


def template_letter(state: CopilotState) -> tuple[str, list[Claim]]:
    job = state.job
    facts = state.facts
    claims: list[Claim] = []
    by_kind = {k: [f for f in facts if f.kind == k] for k in {f.kind for f in facts}}
    req = set(job.required_slugs)
    matched = [f for f in by_kind.get("skill", []) if f.skill_slug in req]
    p1 = f"I'm applying for the {job.title} role at {job.organization}."
    head = by_kind.get("headline", [])
    if head:
        s = f"I currently describe myself as: {head[0].text.removeprefix('Headline: ').strip()}."
        p1 += " " + s
        claims.append(Claim(sentence=s, fact_ids=[head[0].id]))
    p2_parts = []
    if matched:
        names = [f.text.removeprefix("Skill: ") for f in matched[:4]]
        s = "My profile covers the role's requirements in " + ", ".join(names) + "."
        p2_parts.append(s)
        claims.append(Claim(sentence=s, fact_ids=[f.id for f in matched[:4]]))
    exp = by_kind.get("experience", [])
    if exp:
        role = exp[0].text.split(":")[0]
        s = f"Most recently I worked as {role}."
        p2_parts.append(s)
        claims.append(Claim(sentence=s, fact_ids=[exp[0].id]))
    years = by_kind.get("years", [])
    if years:
        s = f"I bring {years[0].text}."
        p2_parts.append(s)
        claims.append(Claim(sentence=s, fact_ids=[years[0].id]))
    hl = by_kind.get("highlight", [])
    if hl:
        s = hl[0].text if hl[0].text.endswith(".") else hl[0].text + "."
        p2_parts.append(s)
        claims.append(Claim(sentence=s, fact_ids=[hl[0].id]))
    missing = state.fit.missing if state.fit else []
    p3 = ""
    if missing:
        p3 = f"I'm keen to build on {', '.join(missing[:3])} in this role. "
    p3 += "I'd welcome the chance to discuss how I can help your team. Thank you for considering my application."
    paragraphs = [
        p1,
        " ".join(p2_parts) or "I'm interested in this role and its responsibilities.",
        p3,
    ]
    return "\n\n".join(paragraphs), claims


async def draft(state: CopilotState, rt: Runtime) -> dict:
    job = state.job
    content = (
        f"Job: {job.title} at {job.organization}\n"
        f"Required skills: {', '.join(job.required) or 'not listed'}\n"
        f"Nice to have: {', '.join(job.nice) or 'none'}\n"
        f"Workplace: {job.workplace}{' · ' + job.location if job.location else ''}\n"
        "Job description:\n"
        + untrusted("job_description", state.job_description, limit=3000)
        + "\n\nVerified facts about the candidate:\n"
        + untrusted("candidate_facts", facts_block(state.facts), limit=5000)
    )
    out = await rt.llm(
        COPILOT_LETTER,
        content,
        LetterOut,
        system_vars={"tone": state.tone},
        temperature=0.4,
        max_output_tokens=900,
    )
    if out is None:
        text, claims = template_letter(state)
        rt.note(source="template")
        return {"draft": text, "claims": claims, "draft_source": "template"}
    text = "\n\n".join(clean(p, 1500).strip() for p in out.paragraphs if p.strip())
    rt.note(source="llm", words=len(text.split()))
    return {"draft": text, "claims": out.claims, "draft_source": "llm"}


async def check_draft(
    db,
    text: str,
    claims: list[Claim],
    facts: list[FactOut],
    required: list[tuple[str, str]],
) -> Check:
    """The hallucination check shared by the copilot and the proposal assistant.

    ``required`` is the listing's (slug, name) requirements. Every claim must cite known fact ids;
    taxonomy skills named in the text but absent from the facts, and numbers that appear in no
    fact, are flagged for the person to review.
    """
    ids = {f.id for f in facts}
    check = Check()
    for c in claims:
        bad = [i for i in c.fact_ids if i not in ids]
        check.unknown_fact_ids += bad
        if not c.fact_ids or len(bad) == len(c.fact_ids):
            check.unsupported_claims.append(c.sentence)
    low = text.lower()
    have = {f.skill_slug for f in facts if f.skill_slug}
    skills = (await db.execute(select(Skill.slug, Skill.name, Skill.aliases))).all()
    for slug, name, aliases in skills:
        if slug in have:
            continue
        for term in {name, *(aliases or [])}:
            if len(term) >= 2 and re.search(
                rf"(?<![a-z0-9]){re.escape(term.lower())}(?![a-z0-9])", low
            ):
                check.unverified_skills.append(name)
                break
    # Skills the listing requires may be named as "keen to learn"; still flagged for the human.
    fact_text = " ".join(f.text for f in facts).lower()
    for num in sorted(set(_NUM.findall(text))):
        if num not in fact_text:
            check.unverified_numbers.append(num)
    check.uncovered_requirements = [n for s, n in required if s not in have]
    check.unverified_skills = sorted(set(check.unverified_skills))
    return check


async def verify(state: CopilotState, rt: Runtime) -> dict:
    required = list(zip(state.job.required_slugs, state.job.required, strict=False))
    check = await check_draft(rt.db, state.draft or "", state.claims, state.facts, required)
    rt.note(issues=check.issues, uncovered=len(check.uncovered_requirements))
    return {"check": check}


async def propose(state: CopilotState, rt: Runtime) -> dict:
    payload = SUBMIT_APPLICATION.input(
        job_id=state.job_id,
        cover_letter=state.draft or "",
        resume_document_id=state.resume_document_id,
    )
    approval = await rt.propose(
        SUBMIT_APPLICATION.name,
        payload,
        summary=f"Apply to {state.job.title} at {state.job.organization}",
    )
    return {"pending_approval_id": approval.id}


async def execute(state: CopilotState, rt: Runtime) -> dict:
    a = rt.approval
    if a is None or a.id != state.pending_approval_id:
        rt.note(error="no matching approval")
        return {"outcome": "failed", "outcome_message": "This approval doesn't match the draft."}
    if a.status == ApprovalStatus.REJECTED:
        rt.note(decision="rejected")
        return {"outcome": "rejected", "pending_approval_id": None}
    try:
        app = await rt.call_tool(
            SUBMIT_APPLICATION.name, a.payload, allowed={SUBMIT_APPLICATION.name}
        )
    except AppError as exc:
        await rt.close_approval(ApprovalStatus.FAILED, error=exc.message)
        rt.note(decision="approved", result="refused", code=exc.code)
        return {"outcome": "failed", "outcome_message": exc.message, "pending_approval_id": None}
    await rt.close_approval(ApprovalStatus.EXECUTED, result={"application_id": str(app.id)})
    rt.note(decision="approved", result="submitted")
    return {
        "outcome": "submitted",
        "application_id": app.id,
        "draft": a.payload.get("cover_letter"),
        "pending_approval_id": None,
    }


def _route(state: CopilotState) -> str:
    return "execute" if state.decision else "load_job"


def build():
    g = StateGraph(CopilotState)
    order = ["load_job", "load_facts", "fit", "draft", "verify", "propose"]
    fns = {
        "load_job": load_job,
        "load_facts": load_facts,
        "fit": fit,
        "draft": draft,
        "verify": verify,
        "propose": propose,
        "execute": execute,
    }
    for name, fn in fns.items():
        g.add_node(name, node(name, fn))
    g.add_conditional_edges(START, _route, {"execute": "execute", "load_job": "load_job"})
    for a, b in zip(order, order[1:], strict=False):
        g.add_edge(a, b)
    g.add_edge("propose", END)
    g.add_edge("execute", END)
    return g.compile()


GRAPH = build()
NODES = ["load_job", "load_facts", "fit", "draft", "verify", "propose", "execute"]


def public(state: CopilotState) -> dict:
    return {
        "job": state.job.model_dump(mode="json") if state.job else None,
        "fit": state.fit.model_dump() if state.fit else None,
        "facts": [f.model_dump() for f in state.facts],
        "draft": state.draft,
        "draft_source": state.draft_source,
        "claims": [c.model_dump() for c in state.claims],
        "check": state.check.model_dump(),
        "outcome": state.outcome,
        "outcome_message": state.outcome_message,
        "application_id": str(state.application_id) if state.application_id else None,
    }
