"""Recruiter shortlist assistant: load_job → applicants → evidence → summarise → verify.

For one job the recruiter can hire for, the assistant reads only that job's applicants and, for
each, lays out evidence (profile facts and matching CV lines) against the published criteria,
then writes a short neutral summary citing that evidence. Applicants stay in submission order and
get no score: the assistant never ranks or recommends a decision.

Coverage of required skills is computed in code, not by the model. Model summaries that cite
evidence ids which do not exist have those citations removed; a summary left uncited is replaced
by the rule-based summary.

Moving a candidate is a separate, human-confirmed action: the recruiter proposes it from the
panel, confirms it, and the confirmation re-enters this graph at **execute**, which calls
`move_application_stage` with exactly the confirmed payload.
"""

from __future__ import annotations

import asyncio
import re
import uuid
from typing import Literal

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.ai.agents.runtime import Runtime, node
from app.ai.facts import Fact, facts_block
from app.ai.prompts import SHORTLIST_SUMMARY
from app.ai.safety import clean, injection_signals, untrusted
from app.ai.tools import GET_EVIDENCE, GET_JOB, LIST_APPLICANTS, MOVE_STAGE
from app.core.errors import AppError
from app.models import ApprovalStatus

WORKFLOW = "shortlist_assistant"
MAX_MODEL_SUMMARIES = 12
_CITE = re.compile(r"\[E(\d+)\]")


class EvidenceOut(BaseModel):
    id: str
    kind: str
    text: str
    source: str
    skill_slug: str | None = None


class Review(BaseModel):
    application_id: uuid.UUID
    name: str
    stage: str
    allowed_stages: list[str] = []
    resume_label: str | None = None
    evidence: list[EvidenceOut] = []
    matched_required: list[str] = []
    missing_required: list[str] = []
    matched_nice: list[str] = []
    summary: str | None = None
    summary_source: Literal["llm", "rules"] | None = None
    removed_citations: int = 0
    signals: list[str] = []  # injection-like text found in this applicant's material
    # Questions to verify the published criteria in an interview: built from the same templates
    # for every applicant, from coverage only (never from the person's name or background).
    interview_questions: list[str] = []


class JobInfo(BaseModel):
    id: uuid.UUID
    title: str
    organization_id: uuid.UUID
    required: list[str] = []
    required_slugs: list[str] = []
    nice: list[str] = []
    nice_slugs: list[str] = []


class ShortlistState(BaseModel):
    job_id: uuid.UUID
    job: JobInfo | None = None
    job_description: str = ""
    reviews: list[Review] = []
    # Set when resuming after a confirmed stage move.
    decision: Literal["approve", "reject"] | None = None
    last_action: dict | None = None


class SummaryOut(BaseModel):
    summary: str = Field(max_length=1200)


# ── Nodes ──────────────────────────────────────────────────────────────────────


async def load_job(state: ShortlistState, rt: Runtime) -> dict:
    # list_job_applicants enforces hiring permission; get_job only needs visibility.
    brief = await rt.call_tool(GET_JOB.name, {"job_id": state.job_id}, allowed={GET_JOB.name})
    return {
        "job": JobInfo(
            id=brief.id,
            title=brief.title,
            organization_id=brief.organization_id,
            required=[n for _s, n in brief.required],
            required_slugs=[s for s, _n in brief.required],
            nice=[n for _s, n in brief.nice],
            nice_slugs=[s for s, _n in brief.nice],
        ),
        "job_description": brief.description[:6000],
    }


async def applicants(state: ShortlistState, rt: Runtime) -> dict:
    found = await rt.call_tool(
        LIST_APPLICANTS.name, {"job_id": state.job_id}, allowed={LIST_APPLICANTS.name}
    )
    rt.note(applicants=len(found))
    return {
        "reviews": [
            Review(
                application_id=a.application_id,
                name=a.name,
                stage=a.stage,
                allowed_stages=a.allowed_stages,
                resume_label=a.resume_label,
            )
            for a in found
        ]
    }


def _coverage(job: JobInfo, evidence: list[Fact]) -> tuple[list[str], list[str], list[str]]:
    slugs = {f.skill_slug for f in evidence if f.skill_slug}
    cv_text = " ".join(f.text.lower() for f in evidence if f.kind == "cv_line")

    def has(slug: str, name: str) -> bool:
        if slug in slugs:
            return True
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(name.lower())}(?![a-z0-9])", cv_text))

    matched = [n for s, n in zip(job.required_slugs, job.required, strict=False) if has(s, n)]
    missing = [n for s, n in zip(job.required_slugs, job.required, strict=False) if not has(s, n)]
    nice = [n for s, n in zip(job.nice_slugs, job.nice, strict=False) if has(s, n)]
    return matched, missing, nice


def interview_questions(matched: list[str], missing: list[str]) -> list[str]:
    out = []
    for skill in missing[:2]:
        out.append(
            f"The role asks for {skill} and the application shows no evidence of it: "
            f"how have you worked with {skill}, or how would you get up to speed?"
        )
    for skill in matched[:2]:
        out.append(f"Walk me through a recent piece of work with {skill}: what was your part?")
    out.append("Which part of this role would you want to learn more about in the first months?")
    return out[:4]


async def evidence(state: ShortlistState, rt: Runtime) -> dict:
    reviews = []
    for r in state.reviews:
        facts: list[Fact] = await rt.call_tool(
            GET_EVIDENCE.name,
            {"job_id": state.job_id, "application_id": r.application_id},
            allowed={GET_EVIDENCE.name},
        )
        matched, missing, nice = _coverage(state.job, facts)
        signals = sorted({s for f in facts for s in injection_signals(f.text)})
        reviews.append(
            r.model_copy(
                update={
                    "evidence": [EvidenceOut(**f.__dict__) for f in facts],
                    "matched_required": matched,
                    "missing_required": missing,
                    "matched_nice": nice,
                    "signals": signals,
                    "interview_questions": interview_questions(matched, missing),
                }
            )
        )
    rt.note(
        reviewed=len(reviews),
        flagged=sum(1 for r in reviews if r.signals),
        evidence=sum(len(r.evidence) for r in reviews),
    )
    return {"reviews": reviews}


def rule_summary(job: JobInfo, r: Review) -> str:
    skill_ev = {e.skill_slug: e.id for e in r.evidence if e.skill_slug}
    parts = []
    if job.required:
        cites = " ".join(
            f"[{skill_ev[s]}]"
            for s, n in zip(job.required_slugs, job.required, strict=False)
            if s in skill_ev and n in r.matched_required
        )
        parts.append(
            f"Covers {len(r.matched_required)} of {len(job.required)} required skills"
            + (f": {', '.join(r.matched_required)} {cites}".rstrip() if r.matched_required else "")
            + "."
        )
    if r.missing_required:
        parts.append(f"No evidence found for {', '.join(r.missing_required)}.")
    years = next((e for e in r.evidence if e.kind == "years"), None)
    if years:
        parts.append(f"{years.text[0].upper()}{years.text[1:]} [{years.id}].")
    exp = next((e for e in r.evidence if e.kind == "experience"), None)
    if exp:
        parts.append(f"Most recent role: {exp.text.split(':')[0]} [{exp.id}].")
    return " ".join(parts) or "No profile evidence available for this applicant."


async def summarise(state: ShortlistState, rt: Runtime) -> dict:
    job = state.job
    criteria = (
        f"Job: {job.title}\nRequired: {', '.join(job.required) or 'not listed'}\n"
        f"Nice to have: {', '.join(job.nice) or 'none'}\nDescription:\n"
        + untrusted("job_description", state.job_description, limit=2000)
    )
    sem = asyncio.Semaphore(4)

    async def one(i: int, r: Review) -> Review:
        if i >= MAX_MODEL_SUMMARIES or not r.evidence:
            return r.model_copy(update={"summary": rule_summary(job, r), "summary_source": "rules"})
        async with sem:
            out = await rt.llm(
                SHORTLIST_SUMMARY,
                criteria
                + "\n\nEvidence for this applicant:\n"
                + untrusted(
                    "applicant_evidence",
                    facts_block([Fact(e.id, e.kind, e.text, e.source) for e in r.evidence]),
                    limit=4000,
                ),
                SummaryOut,
                max_output_tokens=300,
            )
        if out is None:
            return r.model_copy(update={"summary": rule_summary(job, r), "summary_source": "rules"})
        return r.model_copy(update={"summary": clean(out.summary, 1200), "summary_source": "llm"})

    reviews = list(await asyncio.gather(*(one(i, r) for i, r in enumerate(state.reviews))))
    rt.note(
        llm=sum(r.summary_source == "llm" for r in reviews),
        rules=sum(r.summary_source == "rules" for r in reviews),
    )
    return {"reviews": reviews}


async def verify(state: ShortlistState, rt: Runtime) -> dict:
    out, removed_total, replaced = [], 0, 0
    for r in state.reviews:
        valid = {e.id for e in r.evidence}
        removed = 0

        def keep(m: re.Match, valid=valid) -> str:
            nonlocal removed
            if f"E{m.group(1)}" in valid:
                return m.group(0)
            removed += 1
            return ""

        text = re.sub(r"\s+([.,;:])", r"\1", _CITE.sub(keep, r.summary or "")).strip()
        update = {"summary": text, "removed_citations": removed}
        if r.summary_source == "llm" and not _CITE.search(text):
            update = {"summary": rule_summary(state.job, r), "summary_source": "rules"}
            replaced += 1
        removed_total += removed
        out.append(r.model_copy(update=update))
    rt.note(removed_citations=removed_total, replaced=replaced)
    return {"reviews": out}


async def execute(state: ShortlistState, rt: Runtime) -> dict:
    a = rt.approval
    if a is None:
        return {"last_action": {"status": "failed", "message": "No approval."}}
    if a.status == ApprovalStatus.REJECTED:
        rt.note(decision="rejected")
        return {"last_action": {"status": "rejected", "approval_id": str(a.id)}}
    try:
        app = await rt.call_tool(MOVE_STAGE.name, a.payload, allowed={MOVE_STAGE.name})
    except AppError as exc:
        await rt.close_approval(ApprovalStatus.FAILED, error=exc.message)
        rt.note(decision="approved", result="refused", code=exc.code)
        return {
            "last_action": {"status": "failed", "message": exc.message, "approval_id": str(a.id)}
        }
    await rt.close_approval(ApprovalStatus.EXECUTED, result={"stage": app.stage.value})
    from app.services.applications import allowed_stages

    reviews = [
        r.model_copy(update={"stage": app.stage.value, "allowed_stages": allowed_stages(app.stage)})
        if r.application_id == app.id
        else r
        for r in state.reviews
    ]
    rt.note(decision="approved", result="moved", stage=app.stage.value)
    return {
        "reviews": reviews,
        "last_action": {
            "status": "executed",
            "approval_id": str(a.id),
            "application_id": str(app.id),
            "stage": app.stage.value,
        },
    }


def _route(state: ShortlistState) -> str:
    return "execute" if state.decision else "load_job"


def build():
    g = StateGraph(ShortlistState)
    order = ["load_job", "applicants", "evidence", "summarise", "verify"]
    fns = {
        "load_job": load_job,
        "applicants": applicants,
        "evidence": evidence,
        "summarise": summarise,
        "verify": verify,
        "execute": execute,
    }
    for name, fn in fns.items():
        g.add_node(name, node(name, fn))
    g.add_conditional_edges(START, _route, {"execute": "execute", "load_job": "load_job"})
    for a, b in zip(order, order[1:], strict=False):
        g.add_edge(a, b)
    g.add_edge("verify", END)
    g.add_edge("execute", END)
    return g.compile()


GRAPH = build()
NODES = ["load_job", "applicants", "evidence", "summarise", "verify", "execute"]


def public(state: ShortlistState) -> dict:
    return {
        "job": state.job.model_dump(mode="json") if state.job else None,
        "reviews": [r.model_dump(mode="json") for r in state.reviews],
        "last_action": state.last_action,
    }
