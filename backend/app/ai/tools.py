"""The tool catalogue. Every agent action on data goes through one of these.

Read tools re-check the caller's permission on every call (ownership, org membership, job
binding), whatever the graph believes. Write tools wrap the same service functions as the HTTP
API and run only with an approval the run's owner granted for that exact payload (enforced by
`Runtime.call_tool`). Logged arguments are IDs, options and lengths, never free text.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select

from app.ai.agents.runtime import TOOLS, Runtime, Tool, register
from app.ai.facts import Fact, JobBrief, cv_evidence, job_brief, profile_facts
from app.ai.rag.retrieve import Passage, search
from app.core.config import get_settings
from app.core.errors import AppError, NotFound
from app.core.redis import enforce_rate_limit
from app.ml.recommend import Fit, fit_for
from app.models import (
    Application,
    Job,
    JobStatus,
    OrganizationMember,
    Project,
    ProjectStatus,
    Proposal,
    User,
)
from app.services import applications as app_svc
from app.services import marketplace as mk
from app.services import metrics as metrics_svc
from app.services import proposals as proposal_svc
from app.services import triage as triage_svc
from app.services.access import (
    HIRING_ROLES,
    STAFF_ROLES,
    membership,
    require_member,
    require_staff,
)
from app.services.listing_search import Filters, Listing, search_listings
from app.services.metrics import Metric
from app.services.triage import TriageItem

# ── Knowledge search (read) ────────────────────────────────────────────────────


class SearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=200)


def _search_tool(name: str, sources: set[str], description: str) -> Tool:
    async def run(rt: Runtime, a: SearchIn) -> list[Passage]:
        return await search(rt.db, rt.user.id, a.query, sources=sources, k=4)

    return register(
        Tool(
            name=name,
            kind="read",
            description=description,
            input=SearchIn,
            fn=run,
            summarize=lambda ps: {
                "passages": len(ps),
                "flagged": sum(1 for p in ps if p.signals),
            },
            log_args=lambda a: {"query_chars": len(a.query)},
        )
    )


SEARCH_HELP = _search_tool(
    "search_help_centre",
    {"help", "policy"},
    "Nuvra help centre and policies: how features work, rules, safety, privacy.",
)
SEARCH_GUIDES = _search_tool(
    "search_career_guides",
    {"career_guide"},
    "Career guides: CV writing, cover letters, interviews, pay negotiation, scams, freelancing.",
)
SEARCH_MINE = _search_tool(
    "search_my_documents",
    {"resume"},
    "The user's own CVs that they switched on for the assistant.",
)

SOURCE_MAP = {"help": {"help", "policy"}, "guides": {"career_guide"}, "mine": {"resume"}}


class SearchAllIn(BaseModel):
    query: str = Field(min_length=2, max_length=200)
    sources: list[Literal["help", "guides", "mine"]] = Field(min_length=1, max_length=3)


async def _search_all(rt: Runtime, a: SearchAllIn) -> list[Passage]:
    sources = set().union(*(SOURCE_MAP[s] for s in a.sources))
    return await search(rt.db, rt.user.id, a.query, sources=sources, k=6)


SEARCH_ALL = register(
    Tool(
        name="search_knowledge",
        kind="read",
        description="One ranked search across several of the sources above.",
        input=SearchAllIn,
        fn=_search_all,
        summarize=lambda ps: {"passages": len(ps), "flagged": sum(1 for p in ps if p.signals)},
        log_args=lambda a: {"query_chars": len(a.query), "sources": a.sources},
    )
)

# ── Candidate tools (read) ─────────────────────────────────────────────────────


class NoArgs(BaseModel):
    pass


async def _my_facts(rt: Runtime, _a: NoArgs) -> list[Fact]:
    return await profile_facts(rt.db, rt.user.id)


GET_PROFILE_FACTS = register(
    Tool(
        name="get_profile_facts",
        kind="read",
        description="The signed-in user's verified profile facts.",
        input=NoArgs,
        fn=_my_facts,
        summarize=lambda fs: {"facts": len(fs), "skills": sum(f.kind == "skill" for f in fs)},
    )
)


class JobIn(BaseModel):
    job_id: uuid.UUID


async def _load_job_for(rt: Runtime, job_id: uuid.UUID) -> Job:
    job = await rt.db.get(Job, job_id)
    if job is None:
        raise NotFound("Job not found.")
    if job.status != JobStatus.PUBLISHED and not await membership(
        rt.db, rt.user.id, job.organization_id
    ):
        raise NotFound("Job not found.")
    return job


async def _get_job(rt: Runtime, a: JobIn) -> JobBrief:
    return await job_brief(rt.db, await _load_job_for(rt, a.job_id))


GET_JOB = register(
    Tool(
        name="get_job",
        kind="read",
        description="A published job (or one in the user's workspace) with its requirements.",
        input=JobIn,
        fn=_get_job,
        summarize=lambda j: {"required": len(j.required), "nice": len(j.nice)},
    )
)


async def _fit(rt: Runtime, a: JobIn) -> Fit | None:
    job = await _load_job_for(rt, a.job_id)
    fit, _info = await fit_for(rt.db, rt.user.id, job)
    return fit


COMPUTE_FIT = register(
    Tool(
        name="compute_fit",
        kind="read",
        description="Job-fit score, band, factors and matched/missing skills for the user.",
        input=JobIn,
        fn=_fit,
        summarize=lambda f: (
            {"band": f.band, "matched": len(f.matched), "missing": len(f.missing)}
            if f
            else {"band": None}
        ),
    )
)

# ── Freelancer tools (read) ────────────────────────────────────────────────────


@dataclass
class ProjectBrief:
    id: uuid.UUID
    organization_id: uuid.UUID
    title: str
    organization: str
    description: str
    budget_type: str
    budget_min: Decimal | None
    budget_max: Decimal | None
    currency: str
    duration_weeks: int | None
    skills: list[tuple[str, str]] = field(default_factory=list)  # (slug, name)


class ProjectIn(BaseModel):
    project_id: uuid.UUID


async def _get_project(rt: Runtime, a: ProjectIn) -> ProjectBrief:
    p = await rt.db.get(Project, a.project_id)
    if p is None or (
        p.status != ProjectStatus.OPEN
        and not await membership(rt.db, rt.user.id, p.organization_id)
    ):
        raise NotFound("Project not found.")
    org = (await mk.orgs_by_id(rt.db, {p.organization_id}))[p.organization_id]
    skills = (await mk.project_skills(rt.db, [p.id])).get(p.id, [])
    return ProjectBrief(
        id=p.id,
        organization_id=p.organization_id,
        title=p.title,
        organization=org.name,
        description=p.description,
        budget_type=p.budget_type.value,
        budget_min=p.budget_min,
        budget_max=p.budget_max,
        currency=p.currency,
        duration_weeks=p.duration_weeks,
        skills=[(s.slug, s.name) for s in skills],
    )


GET_PROJECT = register(
    Tool(
        name="get_project",
        kind="read",
        description="An open freelance project (or one in the user's workspace) with its skills.",
        input=ProjectIn,
        fn=_get_project,
        summarize=lambda p: {"skills": len(p.skills), "budget_type": p.budget_type},
    )
)

# ── Recruiter tools (read) ─────────────────────────────────────────────────────


class Applicant(BaseModel):
    application_id: uuid.UUID
    applicant_id: uuid.UUID
    name: str
    stage: str
    resume_document_id: uuid.UUID | None
    resume_label: str | None
    allowed_stages: list[str]


async def _hiring_job(rt: Runtime, job_id: uuid.UUID) -> Job:
    job = await rt.db.get(Job, job_id)
    if job is None:
        raise NotFound("Job not found.")
    await require_member(rt.db, rt.user, job.organization_id, HIRING_ROLES, resource="Job")
    return job


async def _applicants(rt: Runtime, a: JobIn) -> list[Applicant]:
    job = await _hiring_job(rt, a.job_id)
    rows = await rt.db.execute(
        select(Application, User.full_name)
        .join(User, User.id == Application.applicant_id)
        .where(Application.job_id == job.id, Application.stage != "withdrawn")
        .order_by(Application.created_at)  # submission order: the assistant never ranks
        .limit(25)
    )
    return [
        Applicant(
            application_id=app.id,
            applicant_id=app.applicant_id,
            name=name,
            stage=app.stage.value,
            resume_document_id=app.resume_document_id,
            resume_label=app.resume_label,
            allowed_stages=app_svc.allowed_stages(app.stage),
        )
        for app, name in rows.all()
    ]


LIST_APPLICANTS = register(
    Tool(
        name="list_job_applicants",
        kind="read",
        description="Applicants for one job the user can hire for (that job only).",
        input=JobIn,
        fn=_applicants,
        summarize=lambda xs: {"applicants": len(xs)},
    )
)


class EvidenceIn(BaseModel):
    job_id: uuid.UUID
    application_id: uuid.UUID


async def _evidence(rt: Runtime, a: EvidenceIn) -> list[Fact]:
    job = await _hiring_job(rt, a.job_id)
    app = await rt.db.get(Application, a.application_id)
    if app is None or app.job_id != job.id:
        raise NotFound("Application not found.")
    brief = await job_brief(rt.db, job)
    facts = await profile_facts(rt.db, app.applicant_id, prefix="E")
    # Keep what a recruiter needs against the criteria; drop location/workplace preferences.
    facts = [f for f in facts if f.kind not in ("location", "workplace")]
    terms = [name for _slug, name in brief.required + brief.nice]
    facts += await cv_evidence(rt.db, app.resume_document_id, terms, start=len(facts) + 1)
    return facts


GET_EVIDENCE = register(
    Tool(
        name="get_applicant_evidence",
        kind="read",
        description="Profile facts and CV lines for one application to the given job.",
        input=EvidenceIn,
        fn=_evidence,
        summarize=lambda fs: {
            "evidence": len(fs),
            "cv_lines": sum(f.kind == "cv_line" for f in fs),
        },
    )
)

# ── Discovery (read) ───────────────────────────────────────────────────────────


class ListingSearchIn(BaseModel):
    kind: Literal["jobs", "projects", "both"] = "both"
    keywords: list[str] = Field(default_factory=list, max_length=4)
    skills: list[str] = Field(default_factory=list, max_length=8)  # taxonomy slugs
    workplace: Literal["remote", "hybrid", "onsite"] | None = None
    location: str | None = Field(default=None, max_length=80)
    min_salary: Decimal | None = Field(default=None, ge=0)
    min_budget: Decimal | None = Field(default=None, ge=0)
    seniority: Literal["intern", "junior", "mid", "senior", "lead"] | None = None


async def _search_listings(rt: Runtime, a: ListingSearchIn) -> list[Listing]:
    return await search_listings(rt.db, rt.user.id, Filters(**a.model_dump()))


SEARCH_LISTINGS = register(
    Tool(
        name="search_listings",
        kind="read",
        description="Published jobs, approved partner listings and open projects, with the "
        "user's fit for each.",
        input=ListingSearchIn,
        fn=_search_listings,
        summarize=lambda xs: {
            "results": len(xs),
            "jobs": sum(x.kind == "job" for x in xs),
            "partner": sum(x.kind == "partner" for x in xs),
            "projects": sum(x.kind == "project" for x in xs),
        },
        log_args=lambda a: {
            "kind": a.kind,
            "keywords": len(a.keywords),
            "skills": a.skills,
            "workplace": a.workplace,
            "location": bool(a.location),
            "min_salary": a.min_salary is not None,
            "min_budget": a.min_budget is not None,
            "seniority": a.seniority,
        },
    )
)

# ── Access (read) ──────────────────────────────────────────────────────────────


@dataclass
class Access:
    staff: bool
    hiring_org_ids: list[uuid.UUID]


async def _access(rt: Runtime, _a: NoArgs) -> Access:
    rows = await rt.db.scalars(
        select(OrganizationMember.organization_id)
        .where(
            OrganizationMember.user_id == rt.user.id,
            OrganizationMember.role.in_(list(HIRING_ROLES)),
        )
        .order_by(OrganizationMember.organization_id)
    )
    return Access(staff=rt.user.platform_role in STAFF_ROLES, hiring_org_ids=list(rows.all()))


GET_ACCESS = register(
    Tool(
        name="get_my_access",
        kind="read",
        description="What the signed-in user may use: staff role, workspaces they hire for.",
        input=NoArgs,
        fn=_access,
        summarize=lambda a: {"staff": a.staff, "hiring_orgs": len(a.hiring_org_ids)},
    )
)

# ── Staff and workspace analytics (read) ───────────────────────────────────────


async def _queue(rt: Runtime, _a: NoArgs) -> list[TriageItem]:
    require_staff(rt.user)
    return await triage_svc.collect(rt.db)


MODERATION_QUEUE = register(
    Tool(
        name="get_moderation_queue",
        kind="read",
        description="Staff only: open reports and listings waiting for review, with signals.",
        input=NoArgs,
        fn=_queue,
        summarize=lambda xs: {"items": len(xs), "urgent": sum(x.band == "urgent" for x in xs)},
    )
)


class OrgIn(BaseModel):
    organization_id: uuid.UUID


async def _hiring_metrics(rt: Runtime, a: OrgIn) -> list[Metric]:
    await require_member(rt.db, rt.user, a.organization_id, HIRING_ROLES, resource="Organization")
    return await metrics_svc.hiring_metrics(rt.db, a.organization_id)


HIRING_METRICS = register(
    Tool(
        name="get_hiring_metrics",
        kind="read",
        description="Aggregated hiring funnel for one workspace the user hires for.",
        input=OrgIn,
        fn=_hiring_metrics,
        summarize=lambda ms: {"metrics": len(ms)},
    )
)


async def _platform_metrics(rt: Runtime, _a: NoArgs) -> list[Metric]:
    require_staff(rt.user)
    return await metrics_svc.platform_metrics(rt.db)


PLATFORM_METRICS = register(
    Tool(
        name="get_platform_metrics",
        kind="read",
        description="Staff only: aggregated platform totals.",
        input=NoArgs,
        fn=_platform_metrics,
        summarize=lambda ms: {"metrics": len(ms)},
    )
)

# ── Write tools (need an approval) ─────────────────────────────────────────────


class SubmitApplicationIn(BaseModel):
    job_id: uuid.UUID
    cover_letter: str = Field(min_length=20, max_length=5000)
    resume_document_id: uuid.UUID | None = None
    # Proposed as False; only the candidate's approval can set it (same rule as the apply form).
    share_profile_consent: bool = False


async def _submit(rt: Runtime, a: SubmitApplicationIn) -> Application:
    if not a.share_profile_consent:
        raise AppError(
            "Confirm that your profile will be shared with this employer.", code="consent_required"
        )
    limit, window = get_settings().rate_limit_write
    await enforce_rate_limit("write", str(rt.user.id), limit, window)
    return await app_svc.submit_application(
        rt.db,
        rt.user,
        a.job_id,
        cover_letter=a.cover_letter,
        resume_document_id=a.resume_document_id,
        via="copilot",
    )


SUBMIT_APPLICATION = register(
    Tool(
        name="submit_application",
        kind="write",
        description="Submit the approved application.",
        input=SubmitApplicationIn,
        fn=_submit,
        summarize=lambda app: {"application_id": str(app.id)},
        log_args=lambda a: {
            "job_id": str(a.job_id),
            "resume_document_id": str(a.resume_document_id) if a.resume_document_id else None,
            "cover_letter_chars": len(a.cover_letter),
            "share_profile_consent": a.share_profile_consent,
        },
    )
)


class MoveStageIn(BaseModel):
    job_id: uuid.UUID
    application_id: uuid.UUID
    stage: Literal["in_review", "shortlisted", "interview", "offer", "hired", "rejected"]
    reason: str | None = Field(default=None, max_length=500)


async def _move(rt: Runtime, a: MoveStageIn) -> Application:
    return await app_svc.change_stage(
        rt.db,
        rt.user,
        a.application_id,
        a.stage,
        reason=a.reason,
        via="shortlist_assistant",
        job_id=a.job_id,
    )


MOVE_STAGE = register(
    Tool(
        name="move_application_stage",
        kind="write",
        description="Move one applicant of this job to a new stage.",
        input=MoveStageIn,
        fn=_move,
        summarize=lambda app: {"application_id": str(app.id), "stage": app.stage.value},
        log_args=lambda a: {
            "job_id": str(a.job_id),
            "application_id": str(a.application_id),
            "stage": a.stage,
            "reason_chars": len(a.reason or ""),
        },
    )
)


class SubmitProposalIn(BaseModel):
    project_id: uuid.UUID
    cover_letter: str = Field(min_length=50, max_length=6000)
    price: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    timeline_days: int | None = Field(default=None, ge=1, le=730)
    # Proposed as False and with suggested terms; the freelancer's approval must restate price and
    # timeline and give consent (enforced by the approvals endpoint and again here).
    terms_confirmed: bool = False
    share_profile_consent: bool = False


async def _submit_proposal(rt: Runtime, a: SubmitProposalIn) -> Proposal:
    if not a.share_profile_consent:
        raise AppError(
            "Confirm that your profile will be shared with this client.", code="consent_required"
        )
    if not a.terms_confirmed or a.price is None or a.timeline_days is None:
        raise AppError("Confirm your price and timeline first.", code="terms_required")
    limit, window = get_settings().rate_limit_write
    await enforce_rate_limit("write", str(rt.user.id), limit, window)
    return await proposal_svc.submit_proposal(
        rt.db,
        rt.user,
        a.project_id,
        cover_letter=a.cover_letter,
        price=a.price,
        timeline_days=a.timeline_days,
        via="proposal_assistant",
    )


SUBMIT_PROPOSAL = register(
    Tool(
        name="submit_proposal",
        kind="write",
        description="Send the approved proposal with the price and timeline the freelancer set.",
        input=SubmitProposalIn,
        fn=_submit_proposal,
        summarize=lambda prop: {"proposal_id": str(prop.id)},
        log_args=lambda a: {
            "project_id": str(a.project_id),
            "cover_letter_chars": len(a.cover_letter),
            "terms_confirmed": a.terms_confirmed,
            "share_profile_consent": a.share_profile_consent,
        },
    )
)

READ_TOOLS = frozenset(n for n, t in TOOLS.items() if t.kind == "read")
WRITE_TOOLS = frozenset(n for n, t in TOOLS.items() if t.kind == "write")
