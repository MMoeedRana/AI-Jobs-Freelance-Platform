"""Orchestrator ("Ask Nuvra AI"): access → classify → delegate.

One entry point for a free-text request. **access** reads what the user may use (staff role,
workspaces they hire for). **classify** picks one intent from the intents *this user* may use:
a model classifies with the allowed list only, a keyword router runs without one, and an intent
outside the allowed list is never accepted, whatever the model says. **delegate** then either
starts the specialist as a child run (recorded with ``parent_run_id``, with its own trace, tools
and permission checks) or, when the specialist needs a choice made on a page (which job, which
project, which applicant list), hands off with a link.

The orchestrator holds no data tools of its own besides `get_my_access`: routing can't grant
access, and every child re-checks permissions inside its tools.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from typing import Literal

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.ai.agents.runtime import Runtime, create_run, execute, node
from app.ai.prompts import ROUTER_INTENT
from app.ai.safety import clean, injection_signals, untrusted
from app.ai.tools import GET_ACCESS

WORKFLOW = "orchestrator"


@dataclass(frozen=True)
class Intent:
    key: str
    description: str
    audience: Literal["all", "hiring", "staff"] = "all"
    workflow: str | None = None  # run as a child
    href: str | None = None  # or hand off to a page
    label: str = ""


INTENTS: dict[str, Intent] = {
    i.key: i
    for i in (
        Intent(
            "help",
            "Questions about using Nuvra, its rules and safety, or career advice (CVs, cover "
            "letters, interviews, pay, scams, freelancing).",
            workflow="career_assistant",
            label="Career assistant",
        ),
        Intent(
            "discover",
            "Finding jobs, partner listings or freelance projects that match what the user wants.",
            workflow="job_discovery",
            label="Job discovery",
        ),
        Intent(
            "interview",
            "Practising for an interview: questions and feedback.",
            href="/app/interview",
            label="Open interview practice",
        ),
        Intent(
            "apply",
            "Drafting an application or cover letter for a specific job.",
            href="/app/jobs",
            label="Choose a job, then 'Draft with the copilot'",
        ),
        Intent(
            "proposal",
            "Drafting a freelance proposal for a specific project.",
            href="/app/projects",
            label="Choose a project, then 'Draft with the assistant'",
        ),
        Intent(
            "hiring_review",
            "Reviewing or summarising applicants for a job the user hires for.",
            audience="hiring",
            href="/app/hiring",
            label="Open a job, then the 'AI review' tab",
        ),
        Intent(
            "hiring_insights",
            "Explaining the user's own workspace hiring numbers: funnel, review speed, trends.",
            audience="hiring",
            workflow="analytics_narrator",
            label="Hiring insights",
        ),
        Intent(
            "safety_triage",
            "Staff: prioritising the moderation queue (reports and listings awaiting review).",
            audience="staff",
            workflow="safety_triage",
            label="Trust & safety triage",
        ),
        Intent(
            "platform_insights",
            "Staff: explaining platform-wide metrics and trends.",
            audience="staff",
            workflow="analytics_narrator",
            label="Platform insights",
        ),
    )
}

_RULES: list[tuple[str, re.Pattern]] = [
    (
        "safety_triage",
        re.compile(
            r"\b(moderation|moderate|triage|suspicious (listings?|jobs?)|"
            r"(prioriti[sz]e|rank|sort)\b.*\breports?|report queue|review queue|"
            r"what should (moderators|the moderators|we) (look at|review|check|handle) first)\b",
            re.I,
        ),
    ),
    (
        "platform_insights",
        re.compile(
            r"\b(platform|site-?wide|overall|across nuvra)\b.*\b(metrics|stats|"
            r"statistics|numbers|trends?|growth|insights?|overview|health)\b",
            re.I,
        ),
    ),
    (
        "hiring_insights",
        re.compile(
            r"\b(funnel|time to (hire|review)|hiring (stats|metrics|numbers|"
            r"trends?|insights?|performance)|(applicant|application) (numbers|"
            r"stats|trends?)|how (is|are) (our|my|the) hiring (going|doing))\b",
            re.I,
        ),
    ),
    (
        "hiring_review",
        re.compile(
            r"\b(review|shortlist|summari[sz]e|compare)\b.*\b(applicants?|"
            r"candidates)\b",
            re.I,
        ),
    ),
    (
        "interview",
        re.compile(
            r"\b(mock interview|practi[cs]e (for )?(an |my )?interview|interview "
            r"(practice|prep|questions)|prepare (me )?for (an |my )?interview)\b",
            re.I,
        ),
    ),
    (
        "proposal",
        re.compile(
            r"\b(write|draft|help me (write|with)|create)\b.*\b(proposal|bid|pitch)\b", re.I
        ),
    ),
    (
        "apply",
        re.compile(
            r"\b(write|draft|help me (write|with)|create)\b.*\b(cover letter|application)\b"
            r"|\bapply (to|for)\b",
            re.I,
        ),
    ),
    (
        "discover",
        re.compile(
            r"\b(find|search|show|looking for|recommend|suggest|list|any)\b.*\b(jobs?|"
            r"roles?|positions?|projects?|gigs?|openings?|vacanc\w*|listings?)\b"
            r"|^\s*(remote|hybrid|senior|junior|freelance)\b.*\b(jobs?|roles?|projects?)\b",
            re.I,
        ),
    ),
]


def allowed_intents(staff: bool, hiring: bool) -> list[str]:
    return [
        k
        for k, i in INTENTS.items()
        if i.audience == "all"
        or (i.audience == "staff" and staff)
        or (i.audience == "hiring" and hiring)
    ]


def route_by_rules(text: str) -> str:
    """Keyword router: first matching rule wins; otherwise the career assistant answers."""
    for key, rx in _RULES:
        if rx.search(text):
            return key
    return "help"


class AccessOut(BaseModel):
    staff: bool = False
    hiring_org_ids: list[uuid.UUID] = []


class Handoff(BaseModel):
    label: str
    href: str


class OrchestratorState(BaseModel):
    request: str = Field(max_length=500)
    organization_id: uuid.UUID | None = None
    access: AccessOut | None = None
    allowed: list[str] = []
    intent: str | None = None
    confidence: float | None = None
    route_source: Literal["llm", "rules"] | None = None
    refused_intent: str | None = None
    signals: list[str] = []
    child_run_id: uuid.UUID | None = None
    child_workflow: str | None = None
    child_status: str | None = None
    child_output: dict | None = None
    handoff: Handoff | None = None
    message: str | None = None


class RouteOut(BaseModel):
    intent: str
    confidence: float = Field(ge=0, le=1)
    query: str | None = Field(default=None, max_length=300)


async def access(state: OrchestratorState, rt: Runtime) -> dict:
    a = await rt.call_tool(GET_ACCESS.name, {}, allowed={GET_ACCESS.name})
    allowed = allowed_intents(a.staff, bool(a.hiring_org_ids))
    rt.note(staff=a.staff, hiring_orgs=len(a.hiring_org_ids), intents=len(allowed))
    return {"access": AccessOut(staff=a.staff, hiring_org_ids=a.hiring_org_ids), "allowed": allowed}


async def classify(state: OrchestratorState, rt: Runtime) -> dict:
    text = clean(state.request, 500)
    rules = route_by_rules(text)
    signals = injection_signals(text)
    intent, confidence, source, refused = rules, None, "rules", None
    if not signals:
        listing = "\n".join(f'- "{k}": {INTENTS[k].description}' for k in state.allowed)
        listing += '\n- "unsupported": anything else.'
        out = await rt.llm(
            ROUTER_INTENT,
            untrusted("user_request", text, limit=500),
            RouteOut,
            system_vars={"intents": listing},
            temperature=0.0,
            max_output_tokens=150,
        )
        if out is not None:
            if out.intent in state.allowed or out.intent == "unsupported":
                intent, confidence, source = out.intent, out.confidence, "llm"
                if out.intent == "unsupported" and rules != "help":
                    intent, source = rules, "rules"  # an explicit keyword match beats a shrug
                elif out.confidence < 0.5 and rules != "help" and rules != out.intent:
                    intent, source = rules, "rules"
            else:
                rt.note(model_intent_refused=out.intent)
    if intent not in state.allowed and intent != "unsupported":
        refused, intent = intent, "unsupported"
    rt.note(intent=intent, source=source, refused=refused, signals=signals or None)
    return {
        "intent": intent,
        "confidence": confidence,
        "route_source": source,
        "refused_intent": refused,
        "signals": signals,
    }


async def _child(rt: Runtime, workflow: str, state, *, input: dict, organization_id=None):
    from app.ai.agents.registry import WORKFLOWS  # the registry imports this module

    w = WORKFLOWS[workflow]
    child = await create_run(
        rt.db,
        workflow=workflow,
        user=rt.user,
        input=input,
        organization_id=organization_id,
        request_id=rt.run.request_id,
        parent_run_id=rt.run.id,
    )
    final = await execute(rt.db, child, rt.user, w.graph, state, max_steps=w.max_steps)
    return child, w.public(final)


async def delegate(state: OrchestratorState, rt: Runtime) -> dict:
    from app.ai.agents import advisor, discovery, narrator, triage

    intent = INTENTS.get(state.intent or "")
    if intent is None:
        msg = (
            "That needs access you don't have, so I can't route it."
            if state.refused_intent
            else "I can't help with that here. Try asking about jobs, projects, interviews, "
            "applications or how Nuvra works."
        )
        rt.note(delegated=None)
        return {"message": msg}
    if intent.href:
        rt.note(handoff=intent.key)
        return {
            "handoff": Handoff(label=intent.label, href=intent.href),
            "message": "This needs a choice on the page, so I'll take you there.",
        }
    text = clean(state.request, 500)
    org_id = None
    if intent.key == "help":
        question = text if len(text) >= 3 else "How does Nuvra work?"
        child_state = advisor.AdvisorState(question=question[:800])
        child_input = {"sources": child_state.sources, "via": "orchestrator"}
    elif intent.key == "discover":
        child_state = discovery.DiscoveryState(request=text[:300])
        child_input = {"via": "orchestrator"}
    elif intent.key == "safety_triage":
        child_state = triage.TriageState()
        child_input = {"via": "orchestrator"}
    elif intent.key == "platform_insights":
        child_state = narrator.NarratorState(scope="platform")
        child_input = {"scope": "platform", "via": "orchestrator"}
    else:  # hiring_insights
        orgs = state.access.hiring_org_ids if state.access else []
        org_id = (
            state.organization_id if state.organization_id in orgs else (orgs[0] if orgs else None)
        )
        child_state = narrator.NarratorState(scope="hiring", organization_id=org_id)
        child_input = {"scope": "hiring", "organization_id": str(org_id), "via": "orchestrator"}
    child, output = await _child(
        rt, intent.workflow, child_state, input=child_input, organization_id=org_id
    )
    rt.note(delegated=intent.workflow, child_status=child.status.value)
    return {
        "child_run_id": child.id,
        "child_workflow": intent.workflow,
        "child_status": child.status.value,
        "child_output": output,
    }


def build():
    g = StateGraph(OrchestratorState)
    order = ["access", "classify", "delegate"]
    for name, fn in (("access", access), ("classify", classify), ("delegate", delegate)):
        g.add_node(name, node(name, fn))
    g.add_edge(START, "access")
    for a, b in zip(order, order[1:], strict=False):
        g.add_edge(a, b)
    g.add_edge("delegate", END)
    return g.compile()


GRAPH = build()
NODES = ["access", "classify", "delegate"]


def public(state: OrchestratorState) -> dict:
    intent = INTENTS.get(state.intent or "")
    return {
        "request": state.request,
        "intent": state.intent,
        "intent_label": intent.label if intent else None,
        "confidence": state.confidence,
        "route_source": state.route_source,
        "refused": bool(state.refused_intent),
        "flagged": bool(state.signals),
        "child_run_id": str(state.child_run_id) if state.child_run_id else None,
        "child_workflow": state.child_workflow,
        "child_status": state.child_status,
        "child_output": state.child_output,
        "handoff": state.handoff.model_dump() if state.handoff else None,
        "message": state.message,
    }
