"""Phase 4 AI surface: help centre, career assistant, application copilot, shortlist assistant,
run traces and human approvals.

Every run-starting endpoint checks the per-minute rate limit and the daily AI budget, then the
caller's permission on the subject (job, workspace) *before* a run exists; tools check again
inside the graph. Run detail is owner-only for content; staff see metadata (steps, tool calls,
model calls, approval states) without drafts, answers or payloads.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import timedelta
from pathlib import Path

from fastapi import APIRouter, Query
from pydantic import ValidationError
from sqlalchemy import func, select

from app.ai.agents import (
    advisor,
    copilot,
    discovery,
    interview,
    narrator,
    orchestrator,
    proposal,
    shortlist,
    triage,
)
from app.ai.agents.registry import WORKFLOWS
from app.ai.agents.runtime import Runtime, claim_approval, create_run, execute, payload_hash
from app.ai.prompts import sync_prompts
from app.ai.rag.articles import SOURCE_LABELS, get_article, load_articles
from app.ai.rag.index import index_cv, remove_cv, sync_knowledge_base
from app.ai.router import get_model_router
from app.ai.tools import MOVE_STAGE, SUBMIT_APPLICATION, SUBMIT_PROPOSAL
from app.ai.usage import require_budget, usage_for
from app.api.deps import DB, Ctx, CurrentPrincipal
from app.core.config import get_settings
from app.core.errors import AppError, Conflict, NotFound, PermissionDenied
from app.core.redis import enforce_rate_limit
from app.core.security import utcnow
from app.models import (
    AgentRun,
    AgentRunStatus,
    AgentStep,
    ApprovalStatus,
    Document,
    DocumentStatus,
    HumanApproval,
    Job,
    JobStatus,
    KnowledgeDocument,
    LLMCall,
    PlatformRole,
    Project,
    ProjectStatus,
    Proposal,
    ProposalStatus,
    ToolCallLog,
)
from app.schemas.agents import (
    AIOverview,
    ApprovalOut,
    ArticleBrief,
    ArticleOut,
    ArticleSection,
    AskIn,
    AssistantIn,
    AssistantToggleIn,
    CopilotIn,
    DecisionIn,
    DiscoverIn,
    InsightsIn,
    InterviewAnswerIn,
    InterviewIn,
    LLMCallOut,
    ProposalDraftIn,
    ProposeMoveIn,
    RunBrief,
    RunOut,
    ShortlistIn,
    StepOut,
    ToolCallOut,
    UsageOut,
)
from app.services.access import HIRING_ROLES, STAFF_ROLES, membership, require_member
from app.services.applications import STAGE_LABEL
from app.services.audit import audit

router = APIRouter(tags=["assistant"])


# ── Help centre (public) ───────────────────────────────────────────────────────


def _brief(a) -> ArticleBrief:
    return ArticleBrief(
        slug=a.slug,
        title=a.title,
        summary=a.summary,
        source_type=a.source_type,
        source_label=SOURCE_LABELS[a.source_type],
    )


@router.get("/help/articles", response_model=list[ArticleBrief], summary="Help centre index")
async def list_articles() -> list[ArticleBrief]:
    return [_brief(a) for a in load_articles()]


@router.get("/help/articles/{slug}", response_model=ArticleOut, summary="One help article")
async def read_article(slug: str) -> ArticleOut:
    a = get_article(slug)
    if a is None:
        raise NotFound("Article not found.")
    related = [_brief(x) for x in load_articles() if x.source_type == a.source_type and x != a]
    return ArticleOut(
        **_brief(a).model_dump(),
        sections=[
            ArticleSection(heading=s.heading, anchor=s.anchor, text=s.text) for s in a.sections
        ],
        related=related[:4],
    )


# ── Shared helpers ─────────────────────────────────────────────────────────────


async def _gate(db, principal) -> None:
    limit, window = get_settings().rate_limit_ai
    await enforce_rate_limit("ai", str(principal.user.id), limit, window)
    await require_budget(db, principal.user.id)


def _is_staff(user) -> bool:
    return user.platform_role in STAFF_ROLES


async def _title(db, run: AgentRun) -> str | None:
    st = run.state or {}
    if run.workflow == advisor.WORKFLOW:
        return (st.get("question") or "")[:80] or None
    for key in ("target", "project"):
        if isinstance(st.get(key), dict) and st[key].get("title"):
            return str(st[key]["title"])[:80]
    for key in ("request", "query"):
        if st.get(key):
            return str(st[key])[:80]
    if st.get("role"):
        return str(st["role"])[:80]
    job_id = st.get("job_id") or (run.input or {}).get("job_id")
    if job_id:
        job = await db.get(Job, uuid.UUID(str(job_id)))
        return job.title if job else None
    project_id = st.get("project_id") or (run.input or {}).get("project_id")
    if project_id:
        project = await db.get(Project, uuid.UUID(str(project_id)))
        return project.title if project else None
    return None


async def _brief_run(db, run: AgentRun, *, owner: bool) -> RunBrief:
    w = WORKFLOWS[run.workflow]
    return RunBrief(
        id=run.id,
        workflow=run.workflow,
        workflow_label=w.label,
        parent_run_id=run.parent_run_id,
        status=run.status.value,
        mode=run.mode,
        subject_type=run.subject_type,
        subject_id=run.subject_id,
        title=await _title(db, run) if owner else None,
        steps_used=run.steps_used,
        llm_calls=run.llm_calls,
        input_tokens=run.input_tokens,
        output_tokens=run.output_tokens,
        duration_ms=run.duration_ms,
        error_code=run.error_code,
        error_message=run.error_message,
        created_at=run.created_at,
        finished_at=run.finished_at,
    )


def _approval_out(a: HumanApproval, *, owner: bool) -> ApprovalOut:
    status = a.status.value
    if a.status == ApprovalStatus.PENDING and a.expires_at <= utcnow():
        status = ApprovalStatus.EXPIRED.value
    return ApprovalOut(
        id=a.id,
        action=a.action,
        summary=a.summary,
        status=status,
        payload=a.payload if owner else None,
        payload_sha256=a.payload_sha256,
        expires_at=a.expires_at,
        decided_at=a.decided_at,
        result=a.result or {},
        error=a.error,
        created_at=a.created_at,
    )


async def _run_out(db, run: AgentRun, *, owner: bool) -> RunOut:
    w = WORKFLOWS[run.workflow]
    steps = (
        await db.scalars(
            select(AgentStep).where(AgentStep.run_id == run.id).order_by(AgentStep.seq)
        )
    ).all()
    calls = (
        await db.scalars(
            select(ToolCallLog).where(ToolCallLog.run_id == run.id).order_by(ToolCallLog.created_at)
        )
    ).all()
    approvals = (
        await db.scalars(
            select(HumanApproval)
            .where(HumanApproval.run_id == run.id)
            .order_by(HumanApproval.created_at)
        )
    ).all()
    llm = (
        await db.scalars(
            select(LLMCall).where(LLMCall.run_id == run.id).order_by(LLMCall.created_at)
        )
    ).all()
    output = None
    if owner and run.state:
        output = w.public(w.state.model_validate(run.state))
    brief = await _brief_run(db, run, owner=owner)
    return RunOut(
        **brief.model_dump(),
        nodes=w.nodes,
        prompts=list(run.prompts or []),
        output=output,
        steps=[StepOut.model_validate(s, from_attributes=True) for s in steps],
        tool_calls=[ToolCallOut.model_validate(c, from_attributes=True) for c in calls],
        approvals=[_approval_out(a, owner=owner) for a in approvals],
        llm=[
            LLMCallOut(
                purpose=c.purpose,
                operation=c.operation,
                provider=c.provider,
                model=c.model,
                status=c.status,
                latency_ms=c.latency_ms,
                input_tokens=c.input_tokens,
                output_tokens=c.output_tokens,
                prompt=f"{c.prompt_key}@{c.prompt_version}" if c.prompt_key else None,
                error=c.error,
                created_at=c.created_at,
            )
            for c in llm
        ],
    )


async def _owned_run(db, principal, run_id: uuid.UUID) -> AgentRun:
    run = await db.get(AgentRun, run_id)
    if run is None or run.user_id != principal.user.id:
        raise NotFound("Run not found.")
    return run


# ── Career assistant ───────────────────────────────────────────────────────────


@router.post("/ai/assistant", response_model=RunOut, summary="Ask the career assistant")
async def ask_assistant(data: AssistantIn, principal: CurrentPrincipal, db: DB, ctx: Ctx) -> RunOut:
    await _gate(db, principal)
    sources = list(dict.fromkeys(data.sources))
    if "mine" in sources:
        enabled = await db.scalar(
            select(func.count(KnowledgeDocument.id)).where(
                KnowledgeDocument.owner_user_id == principal.user.id,
                KnowledgeDocument.source_type == "resume",
            )
        )
        if not enabled:
            sources.remove("mine")
            if not sources:
                raise AppError(
                    "Switch on a CV for the assistant in the Resume centre first.",
                    code="no_documents_enabled",
                )
    run = await create_run(
        db,
        workflow=advisor.WORKFLOW,
        user=principal.user,
        input={"sources": sources, "history_turns": len(data.history)},
        request_id=ctx.request_id,
    )
    state = advisor.AdvisorState(question=data.question, history=data.history, sources=sources)
    await execute(db, run, principal.user, advisor.GRAPH, state)
    return await _run_out(db, run, owner=True)


# ── Application copilot ────────────────────────────────────────────────────────


@router.post(
    "/ai/copilot/applications", response_model=RunOut, summary="Draft an application (approval)"
)
async def start_copilot(data: CopilotIn, principal: CurrentPrincipal, db: DB, ctx: Ctx) -> RunOut:
    user = principal.user
    job = await db.get(Job, data.job_id)
    if job is None or job.status != JobStatus.PUBLISHED:
        raise NotFound("Job not found.")
    if await membership(db, user.id, job.organization_id):
        raise AppError("You can't apply to a job in your own workspace.", code="own_job")
    if data.resume_document_id:
        doc = await db.get(Document, data.resume_document_id)
        if doc is None or doc.owner_user_id != user.id:
            raise NotFound("CV not found.")
        if doc.status != DocumentStatus.READY:
            raise AppError("That CV isn't ready yet. Choose another one.", code="resume_not_ready")
    await _gate(db, principal)
    run = await create_run(
        db,
        workflow=copilot.WORKFLOW,
        user=user,
        input={"job_id": str(job.id), "tone": data.tone, "highlights": bool(data.highlights)},
        subject=("job", job.id),
        request_id=ctx.request_id,
    )
    state = copilot.CopilotState(
        job_id=job.id,
        resume_document_id=data.resume_document_id,
        tone=data.tone,
        highlights=data.highlights,
    )
    await execute(db, run, user, copilot.GRAPH, state)
    return await _run_out(db, run, owner=True)


# ── Interview coach ────────────────────────────────────────────────────────────


@router.post("/ai/interview", response_model=RunOut, summary="Start an interview practice session")
async def start_interview(
    data: InterviewIn, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> RunOut:
    user = principal.user
    if bool(data.job_id) == bool(data.role):
        raise AppError("Choose a job or type a role to practise for.", code="target_required")
    if data.job_id:
        job = await db.get(Job, data.job_id)
        if job is None or (
            job.status != JobStatus.PUBLISHED
            and not await membership(db, user.id, job.organization_id)
        ):
            raise NotFound("Job not found.")
    await _gate(db, principal)
    run = await create_run(
        db,
        workflow=interview.WORKFLOW,
        user=user,
        input={
            "job_id": str(data.job_id) if data.job_id else None,
            "role": bool(data.role),
            "skills": len(data.skills),
            "focus": data.focus,
            "count": data.count,
        },
        subject=("job", data.job_id) if data.job_id else None,
        request_id=ctx.request_id,
    )
    state = interview.InterviewState(
        job_id=data.job_id,
        role=data.role,
        skills_in=data.skills,
        focus=data.focus,
        count=data.count,
        seed=str(run.id),
    )
    await execute(db, run, user, interview.GRAPH, state, max_steps=interview.MAX_STEPS)
    return await _run_out(db, run, owner=True)


async def _practice_run(
    db, principal, run_id: uuid.UUID
) -> tuple[AgentRun, interview.InterviewState]:
    run = await _owned_run(db, principal, run_id)
    if run.workflow != interview.WORKFLOW:
        raise NotFound("Run not found.")
    if run.status != AgentRunStatus.AWAITING_INPUT:
        raise Conflict("This practice session has ended. Start a new one.", code="practice_closed")
    return run, interview.InterviewState.model_validate(run.state)


@router.post(
    "/ai/interview/{run_id}/answers", response_model=RunOut, summary="Answer a practice question"
)
async def answer_question(
    run_id: uuid.UUID, data: InterviewAnswerIn, principal: CurrentPrincipal, db: DB
) -> RunOut:
    run, state = await _practice_run(db, principal, run_id)
    if state.answers_used >= interview.MAX_ANSWERS:
        raise AppError(
            "You've used every answer in this session. Finish it to get your study plan.",
            code="practice_limit",
        )
    if not any(q.id == data.question_id for q in state.questions):
        raise NotFound("Question not found.")
    if not data.answer.strip():
        raise AppError("Write an answer first.", code="empty_answer")
    await _gate(db, principal)
    state.pending = interview.PendingAnswer(question_id=data.question_id, text=data.answer)
    await execute(db, run, principal.user, interview.GRAPH, state, max_steps=interview.MAX_STEPS)
    return await _run_out(db, run, owner=True)


@router.post(
    "/ai/interview/{run_id}/finish", response_model=RunOut, summary="Finish and get a study plan"
)
async def finish_interview(run_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> RunOut:
    run, state = await _practice_run(db, principal, run_id)
    state.finish = True
    await execute(db, run, principal.user, interview.GRAPH, state, max_steps=interview.MAX_STEPS)
    return await _run_out(db, run, owner=True)


# ── Proposal assistant ─────────────────────────────────────────────────────────


@router.post("/ai/proposals", response_model=RunOut, summary="Draft a proposal (approval)")
async def start_proposal(
    data: ProposalDraftIn, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> RunOut:
    user = principal.user
    project = await db.get(Project, data.project_id)
    if project is None or project.status != ProjectStatus.OPEN:
        raise NotFound("Project not found.")
    if await membership(db, user.id, project.organization_id):
        raise AppError("You can't send a proposal to your own workspace.", code="own_project")
    existing = await db.scalar(
        select(Proposal.status).where(
            Proposal.project_id == project.id, Proposal.freelancer_id == user.id
        )
    )
    if existing is not None and existing != ProposalStatus.WITHDRAWN:
        raise Conflict("You've already sent a proposal for this project.", code="already_proposed")
    await _gate(db, principal)
    run = await create_run(
        db,
        workflow=proposal.WORKFLOW,
        user=user,
        input={
            "project_id": str(project.id),
            "tone": data.tone,
            "highlights": bool(data.highlights),
        },
        subject=("project", project.id),
        request_id=ctx.request_id,
    )
    state = proposal.ProposalState(
        project_id=project.id, tone=data.tone, highlights=data.highlights
    )
    await execute(db, run, user, proposal.GRAPH, state)
    return await _run_out(db, run, owner=True)


# ── Job discovery, analytics narrator, orchestrator ────────────────────────────


@router.post("/ai/discover", response_model=RunOut, summary="Find jobs and projects (read-only)")
async def discover(data: DiscoverIn, principal: CurrentPrincipal, db: DB, ctx: Ctx) -> RunOut:
    await _gate(db, principal)
    run = await create_run(
        db,
        workflow=discovery.WORKFLOW,
        user=principal.user,
        input={"request_chars": len(data.request)},
        request_id=ctx.request_id,
    )
    await execute(
        db, run, principal.user, discovery.GRAPH, discovery.DiscoveryState(request=data.request)
    )
    return await _run_out(db, run, owner=True)


@router.post("/ai/insights", response_model=RunOut, summary="Explain hiring or platform metrics")
async def insights_narrative(
    data: InsightsIn, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> RunOut:
    user = principal.user
    if data.scope == "platform":
        _require_staff(user)
        org_id = None
    else:
        if data.organization_id is None:
            raise AppError("Choose a workspace.", code="organization_required")
        await require_member(db, user, data.organization_id, HIRING_ROLES, resource="Organization")
        org_id = data.organization_id
    await _gate(db, principal)
    run = await create_run(
        db,
        workflow=narrator.WORKFLOW,
        user=user,
        input={"scope": data.scope, "organization_id": str(org_id) if org_id else None},
        organization_id=org_id,
        request_id=ctx.request_id,
    )
    state = narrator.NarratorState(scope=data.scope, organization_id=org_id)
    await execute(db, run, user, narrator.GRAPH, state)
    return await _run_out(db, run, owner=True)


@router.post("/ai/ask", response_model=RunOut, summary="Ask Nuvra AI (routes to a specialist)")
async def ask(data: AskIn, principal: CurrentPrincipal, db: DB, ctx: Ctx) -> RunOut:
    await _gate(db, principal)
    run = await create_run(
        db,
        workflow=orchestrator.WORKFLOW,
        user=principal.user,
        input={"request_chars": len(data.request)},
        request_id=ctx.request_id,
    )
    state = orchestrator.OrchestratorState(
        request=data.request, organization_id=data.organization_id
    )
    await execute(db, run, principal.user, orchestrator.GRAPH, state)
    return await _run_out(db, run, owner=True)


# ── Shortlist assistant ────────────────────────────────────────────────────────


@router.post("/ai/shortlist", response_model=RunOut, summary="Summarise applicants for a job")
async def start_shortlist(
    data: ShortlistIn, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> RunOut:
    job = await db.get(Job, data.job_id)
    if job is None:
        raise NotFound("Job not found.")
    await require_member(db, principal.user, job.organization_id, HIRING_ROLES, resource="Job")
    await _gate(db, principal)
    run = await create_run(
        db,
        workflow=shortlist.WORKFLOW,
        user=principal.user,
        input={"job_id": str(job.id)},
        organization_id=job.organization_id,
        subject=("job", job.id),
        request_id=ctx.request_id,
    )
    await execute(db, run, principal.user, shortlist.GRAPH, shortlist.ShortlistState(job_id=job.id))
    return await _run_out(db, run, owner=True)


@router.post(
    "/ai/runs/{run_id}/proposals",
    response_model=ApprovalOut,
    status_code=201,
    summary="Propose a stage move from the shortlist assistant (needs confirmation)",
)
async def propose_move(
    run_id: uuid.UUID, data: ProposeMoveIn, principal: CurrentPrincipal, db: DB
) -> ApprovalOut:
    run = await _owned_run(db, principal, run_id)
    if run.workflow != shortlist.WORKFLOW:
        raise NotFound("Run not found.")
    state = shortlist.ShortlistState.model_validate(run.state)
    job = await db.get(Job, state.job_id)
    if job is None:
        raise NotFound("Job not found.")
    await require_member(db, principal.user, job.organization_id, HIRING_ROLES, resource="Job")
    review = next((r for r in state.reviews if r.application_id == data.application_id), None)
    if review is None:
        raise NotFound("Application not found.")
    if data.stage not in review.allowed_stages:
        raise AppError("That move isn't available for this applicant.", code="invalid_transition")
    rt = Runtime(db=db, run=run, user=principal.user)
    approval = await rt.propose(
        MOVE_STAGE.name,
        MOVE_STAGE.input(
            job_id=state.job_id,
            application_id=data.application_id,
            stage=data.stage,
            reason=data.reason,
        ),
        summary=f"Move {review.name} to {STAGE_LABEL[data.stage]} for {job.title}",
    )
    run.status = AgentRunStatus.AWAITING_APPROVAL
    await db.commit()
    return _approval_out(approval, owner=True)


# ── Approvals ──────────────────────────────────────────────────────────────────


@router.post(
    "/ai/runs/{run_id}/approvals/{approval_id}",
    response_model=RunOut,
    summary="Approve or reject a proposed action",
)
async def decide(
    run_id: uuid.UUID,
    approval_id: uuid.UUID,
    data: DecisionIn,
    principal: CurrentPrincipal,
    db: DB,
    ctx: Ctx,
) -> RunOut:
    run = await _owned_run(db, principal, run_id)
    approval = await db.get(HumanApproval, approval_id)
    if approval is None or approval.run_id != run.id:
        raise NotFound("Approval not found.")
    if approval.status != ApprovalStatus.PENDING:
        raise Conflict("This action was already decided.", code="approval_closed")
    if approval.expires_at <= utcnow():
        approval.status = ApprovalStatus.EXPIRED
        await db.commit()
        raise Conflict(
            "This proposal expired. Start again to get a fresh one.", code="approval_expired"
        )
    if data.payload_sha256 != approval.payload_sha256:
        raise Conflict("This proposal changed since you reviewed it.", code="approval_stale")

    if data.decision == "approve" and approval.action == SUBMIT_APPLICATION.name:
        if not data.share_profile_consent:
            raise AppError(
                "Confirm that your profile will be shared with this employer.",
                code="consent_required",
            )
        payload = dict(approval.payload)
        payload["share_profile_consent"] = True
        if data.cover_letter is not None:
            payload["cover_letter"] = data.cover_letter.strip()
        if data.clear_resume:
            payload["resume_document_id"] = None
        elif data.resume_document_id is not None:
            payload["resume_document_id"] = str(data.resume_document_id)
        payload = SUBMIT_APPLICATION.input.model_validate(payload).model_dump(mode="json")
        approval.payload = payload
        approval.payload_sha256 = payload_hash(approval.action, payload)
    elif data.decision == "approve" and approval.action == SUBMIT_PROPOSAL.name:
        if not data.share_profile_consent:
            raise AppError(
                "Confirm that your profile will be shared with this client.",
                code="consent_required",
            )
        if data.price is None or data.timeline_days is None:
            raise AppError("Set your price and timeline before sending.", code="terms_required")
        if data.resume_document_id is not None or data.clear_resume:
            raise AppError("Proposals don't include a CV.", code="edits_not_allowed")
        payload = dict(approval.payload)
        payload.update(
            share_profile_consent=True,
            terms_confirmed=True,
            price=str(data.price),
            timeline_days=data.timeline_days,
        )
        if data.cover_letter is not None:
            payload["cover_letter"] = data.cover_letter.strip()
        try:
            parsed = SUBMIT_PROPOSAL.input.model_validate(payload)
        except ValidationError as exc:
            raise AppError(
                "Check the proposal: the letter needs at least 50 characters.",
                code="invalid_proposal",
            ) from exc
        payload = parsed.model_dump(mode="json")
        approval.payload = payload
        approval.payload_sha256 = payload_hash(approval.action, payload)
    elif (
        data.cover_letter is not None
        or data.resume_document_id is not None
        or data.price is not None
        or data.timeline_days is not None
    ):
        raise AppError(
            "Only application and proposal drafts can be edited.", code="edits_not_allowed"
        )

    if not await claim_approval(db, approval, principal.user, data.decision):
        raise Conflict("This action was already decided.", code="approval_closed")
    audit(
        db,
        "ai.approval_decided",
        actor_id=principal.user.id,
        organization_id=run.organization_id,
        target_type="agent_run",
        target_id=str(run.id),
        ip=ctx.ip,
        request_id=ctx.request_id,
        proposed_action=approval.action,
        decision=data.decision,
        approval_id=str(approval.id),
    )
    w = WORKFLOWS[run.workflow]
    state = w.state.model_validate({**run.state, "decision": data.decision})
    final = await execute(
        db, run, principal.user, w.graph, state, approval=approval, max_steps=w.max_steps
    )
    # The decision belongs to this resume only; later proposals start clean.
    run.state = {**final.model_dump(mode="json"), "decision": None}
    await db.commit()
    return await _run_out(db, run, owner=True)


# ── Runs, usage ────────────────────────────────────────────────────────────────


@router.get("/ai/runs", response_model=list[RunBrief], summary="My AI runs")
async def my_runs(
    principal: CurrentPrincipal,
    db: DB,
    workflow: str | None = None,
    limit: int = Query(30, ge=1, le=100),
) -> list[RunBrief]:
    q = select(AgentRun).where(AgentRun.user_id == principal.user.id)
    if workflow:
        q = q.where(AgentRun.workflow == workflow)
    runs = (await db.scalars(q.order_by(AgentRun.created_at.desc()).limit(limit))).all()
    return [await _brief_run(db, r, owner=True) for r in runs]


@router.get("/ai/runs/{run_id}", response_model=RunOut, summary="Run trace")
async def run_detail(run_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> RunOut:
    run = await db.get(AgentRun, run_id)
    if run is None:
        raise NotFound("Run not found.")
    owner = run.user_id == principal.user.id
    if not owner and not _is_staff(principal.user):
        raise NotFound("Run not found.")
    return await _run_out(db, run, owner=owner)


@router.get("/ai/usage", response_model=UsageOut, summary="My AI allowance today")
async def my_usage(principal: CurrentPrincipal, db: DB) -> UsageOut:
    u = await usage_for(db, principal.user.id)
    return UsageOut(
        runs=u.runs,
        run_limit=u.run_limit,
        tokens=u.tokens,
        token_limit=u.token_limit,
        resets_at=u.resets_at,
    )


# ── CVs for the assistant (opt-in) ─────────────────────────────────────────────


@router.put(
    "/documents/{document_id}/assistant",
    status_code=204,
    summary="Switch a CV on or off for the career assistant",
)
async def toggle_assistant(
    document_id: uuid.UUID,
    data: AssistantToggleIn,
    principal: CurrentPrincipal,
    db: DB,
    ctx: Ctx,
) -> None:
    doc = await db.get(Document, document_id)
    if doc is None or doc.owner_user_id != principal.user.id:
        raise NotFound("CV not found.")
    if data.enabled:
        if doc.status != DocumentStatus.READY:
            raise AppError(
                "Only processed CVs can be used by the assistant.", code="resume_not_ready"
            )
        kdoc = await index_cv(db, doc)
        chunks = kdoc.chunk_count
    else:
        await remove_cv(db, doc.id)
        chunks = 0
    audit(
        db,
        "document.assistant_enabled" if data.enabled else "document.assistant_disabled",
        actor_id=principal.user.id,
        target_type="document",
        target_id=str(doc.id),
        ip=ctx.ip,
        request_id=ctx.request_id,
        chunks=chunks,
    )
    await db.commit()


# ── Staff: overview, runs, knowledge sync ──────────────────────────────────────

EVAL_REPORT = "var/reports/ai-evals/latest.json"


def _require_staff(user) -> None:
    if not _is_staff(user):
        raise NotFound("Not found.")


def _latest_eval_summary() -> dict | None:
    path = Path(EVAL_REPORT)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("summary")
    except (OSError, ValueError):
        return None


@router.get("/admin/ai/overview", response_model=AIOverview, summary="AI operations overview")
async def ai_overview(principal: CurrentPrincipal, db: DB) -> AIOverview:
    _require_staff(principal.user)
    since = utcnow() - timedelta(days=30)
    runs = (
        await db.execute(
            select(
                AgentRun.workflow,
                AgentRun.status,
                AgentRun.mode,
                func.count(AgentRun.id),
                func.avg(AgentRun.duration_ms),
                func.avg(AgentRun.steps_used),
            )
            .where(AgentRun.created_at >= since)
            .group_by(AgentRun.workflow, AgentRun.status, AgentRun.mode)
        )
    ).all()
    llm = (
        await db.execute(
            select(
                LLMCall.provider,
                LLMCall.model,
                LLMCall.operation,
                LLMCall.status,
                func.count(LLMCall.id),
                func.avg(LLMCall.latency_ms),
                func.coalesce(func.sum(LLMCall.input_tokens), 0),
                func.coalesce(func.sum(LLMCall.output_tokens), 0),
            )
            .where(LLMCall.created_at >= since)
            .group_by(LLMCall.provider, LLMCall.model, LLMCall.operation, LLMCall.status)
        )
    ).all()
    approvals = (
        await db.execute(
            select(HumanApproval.action, HumanApproval.status, func.count(HumanApproval.id))
            .where(HumanApproval.created_at >= since)
            .group_by(HumanApproval.action, HumanApproval.status)
        )
    ).all()
    tools = (
        await db.execute(
            select(
                ToolCallLog.tool,
                ToolCallLog.kind,
                ToolCallLog.status,
                func.count(ToolCallLog.id),
                func.avg(ToolCallLog.duration_ms),
            )
            .where(ToolCallLog.created_at >= since)
            .group_by(ToolCallLog.tool, ToolCallLog.kind, ToolCallLog.status)
        )
    ).all()
    kdocs = (
        await db.execute(
            select(
                KnowledgeDocument.source_type,
                func.count(KnowledgeDocument.id),
                func.coalesce(func.sum(KnowledgeDocument.chunk_count), 0),
                func.coalesce(func.sum(KnowledgeDocument.embedded_count), 0),
            ).group_by(KnowledgeDocument.source_type)
        )
    ).all()
    approvals_out: dict[str, dict[str, int]] = {}
    for action, status, n in approvals:
        approvals_out.setdefault(action, {})[status.value] = n
    evals = await asyncio.to_thread(_latest_eval_summary)
    return AIOverview(
        runs_by_workflow=[
            {
                "workflow": w,
                "label": WORKFLOWS[w].label if w in WORKFLOWS else w,
                "status": st.value,
                "mode": mode,
                "runs": n,
                "avg_ms": round(avg_ms or 0),
                "avg_steps": round(float(avg_steps or 0), 1),
            }
            for w, st, mode, n, avg_ms, avg_steps in runs
        ],
        llm_by_provider=[
            {
                "provider": p,
                "model": m,
                "operation": op,
                "status": st,
                "calls": n,
                "avg_ms": round(avg or 0),
                "input_tokens": int(ti),
                "output_tokens": int(to),
            }
            for p, m, op, st, n, avg, ti, to in llm
        ],
        approvals=approvals_out,
        tools=[
            {"tool": t, "kind": k, "status": st, "calls": n, "avg_ms": round(avg or 0)}
            for t, k, st, n, avg in tools
        ],
        knowledge={
            "by_source": [
                {
                    "source_type": st,
                    "label": SOURCE_LABELS.get(st, st),
                    "documents": n,
                    "chunks": int(ch),
                    "embedded": int(em),
                }
                for st, n, ch, em in kdocs
            ]
        },
        providers=get_model_router().status(),
        evals=evals,
    )


@router.get("/admin/ai/runs", response_model=list[RunBrief], summary="Recent agent runs")
async def admin_runs(
    principal: CurrentPrincipal,
    db: DB,
    workflow: str | None = None,
    status: str | None = None,
    limit: int = Query(50, ge=1, le=200),
) -> list[RunBrief]:
    _require_staff(principal.user)
    q = select(AgentRun)
    if workflow:
        q = q.where(AgentRun.workflow == workflow)
    if status:
        q = q.where(AgentRun.status == status)
    runs = (await db.scalars(q.order_by(AgentRun.created_at.desc()).limit(limit))).all()
    return [await _brief_run(db, r, owner=r.user_id == principal.user.id) for r in runs]


@router.post("/admin/ai/triage", response_model=RunOut, summary="Prioritise the moderation queue")
async def admin_triage(principal: CurrentPrincipal, db: DB, ctx: Ctx) -> RunOut:
    _require_staff(principal.user)
    await _gate(db, principal)
    run = await create_run(
        db,
        workflow=triage.WORKFLOW,
        user=principal.user,
        input={},
        request_id=ctx.request_id,
    )
    await execute(db, run, principal.user, triage.GRAPH, triage.TriageState())
    return await _run_out(db, run, owner=True)


@router.post("/admin/ai/knowledge/sync", summary="Re-index the help centre and record prompts")
async def admin_sync_knowledge(principal: CurrentPrincipal, db: DB, ctx: Ctx) -> dict:
    _require_staff(principal.user)
    if principal.user.platform_role != PlatformRole.ADMIN:
        raise PermissionDenied("Only platform admins can do this.")
    result = await sync_knowledge_base(db)
    prompts = await sync_prompts(db)
    audit(
        db,
        "ai.knowledge_synced",
        actor_id=principal.user.id,
        ip=ctx.ip,
        request_id=ctx.request_id,
        **result.__dict__,
        prompts=prompts,
    )
    await db.commit()
    return {**result.__dict__, "prompts": prompts}
