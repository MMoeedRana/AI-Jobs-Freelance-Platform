"""Agent runtime shared by every LangGraph workflow.

Each workflow is a LangGraph ``StateGraph`` over a typed Pydantic state. This runtime is passed to
the nodes through the graph config and gives them four things, all recorded:

- ``step``: wraps a node: limits steps and wall-clock time, writes an `AgentStep` row.
- ``call_tool``: the only way a node touches data. Checks the tool is on the node's allowlist,
  validates arguments, re-checks permissions inside the tool, enforces a timeout, logs the call.
  Write tools additionally need an approval that the run's owner granted for that exact payload.
- ``llm``: one structured model call through the provider router, logged as `LLMCall` rows and
  counted against the run's and the user's token budgets. Returns None when no provider can
  answer, so every node has a deterministic fallback.
- ``propose``: records a write action as a pending `HumanApproval` instead of doing it.

State is persisted on the run after every invocation; resuming after an approval re-enters the
same graph from that saved state (see ADR 0010 in docs/GUIDE.md).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, Literal, TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.errors import AllProvidersFailed
from app.ai.prompts import Prompt
from app.ai.router import get_model_router
from app.ai.types import ChatMessage, GenerateRequest, ProviderAttempt, Usage
from app.core.config import get_settings
from app.core.errors import AppError, NotFound, PermissionDenied
from app.core.security import utcnow
from app.models import (
    AgentRun,
    AgentRunStatus,
    AgentStep,
    ApprovalStatus,
    HumanApproval,
    LLMCall,
    ToolCallLog,
    User,
)

logger = logging.getLogger("nuvra.agents")
M = TypeVar("M", bound=BaseModel)

RUN_TOKEN_BUDGET = 60_000  # input + output tokens for one run


class AgentLimit(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class ToolDenied(Exception):
    """A tool refused the call (permissions, missing approval, unknown tool)."""


# ── Tools ──────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Tool:
    name: str
    kind: Literal["read", "write"]
    description: str
    input: type[BaseModel]
    fn: Callable[[Runtime, Any], Awaitable[Any]]
    summarize: Callable[[Any], dict] = lambda _r: {}
    log_args: Callable[[Any], dict] = lambda a: a.model_dump(mode="json")
    timeout: float = 15.0


TOOLS: dict[str, Tool] = {}


def register(tool: Tool) -> Tool:
    if tool.name in TOOLS:
        raise ValueError(f"duplicate tool {tool.name}")
    TOOLS[tool.name] = tool
    return tool


def payload_hash(action: str, payload: dict) -> str:
    raw = json.dumps({"action": action, "payload": payload}, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


# ── Runtime ────────────────────────────────────────────────────────────────────


@dataclass
class Runtime:
    db: AsyncSession
    run: AgentRun
    user: User
    approval: HumanApproval | None = None  # set only when resuming to execute an approved write
    max_steps: int = field(default_factory=lambda: get_settings().agent_max_steps)
    deadline: float = field(
        default_factory=lambda: time.monotonic() + get_settings().agent_timeout_seconds
    )
    _seq: int = 0
    _notes: dict = field(default_factory=dict)
    _generations: list[bool] = field(default_factory=list)  # True = a model answered
    _tool_seq: int | None = None

    # ── steps ──────────────────────────────────────────────────────────────
    def note(self, **values: Any) -> None:
        """Attach small, non-sensitive facts (counts, decisions) to the current step."""
        self._notes.update(values)

    async def step(self, name: str, fn: Callable[[Any, Runtime], Awaitable[dict]], state: Any):
        if self.run.steps_used >= self.max_steps:
            raise AgentLimit("max_steps", "This task needed more steps than allowed.")
        if time.monotonic() > self.deadline:
            raise AgentLimit("timeout", "This task took too long.")
        self.run.steps_used += 1
        self._seq = self.run.steps_used
        self._tool_seq = self._seq
        self._notes = {}
        started, t0 = utcnow(), time.perf_counter()
        status, error = "ok", None
        try:
            remaining = max(1.0, self.deadline - time.monotonic())
            async with asyncio.timeout(remaining):
                update_ = await fn(state, self)
            return update_ or {}
        except TimeoutError as exc:
            status, error = "error", "timeout"
            raise AgentLimit("timeout", "This task took too long.") from exc
        except Exception as exc:
            status, error = "error", type(exc).__name__ + (f": {exc}"[:200] if str(exc) else "")
            raise
        finally:
            self.db.add(
                AgentStep(
                    run_id=self.run.id,
                    seq=self._seq,
                    node=name,
                    status=status,
                    started_at=started,
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                    summary=_jsonable(self._notes),
                    error=error,
                )
            )
            await self.db.commit()

    # ── tools ──────────────────────────────────────────────────────────────
    async def call_tool(self, name: str, args: dict | BaseModel, *, allowed: set[str]) -> Any:
        tool = TOOLS.get(name)
        kind = tool.kind if tool else "read"
        raw = args.model_dump(mode="json") if isinstance(args, BaseModel) else dict(args)
        t0 = time.perf_counter()

        async def log(status: str, result: dict | None = None, error: str | None = None, a=None):
            self.db.add(
                ToolCallLog(
                    run_id=self.run.id,
                    step_seq=self._tool_seq,
                    tool=name[:60],
                    kind=kind,
                    status=status,
                    args=_jsonable(tool.log_args(a) if (tool and a is not None) else {}),
                    result=_jsonable(result or {}),
                    error=(error or "")[:300] or None,
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                )
            )

        if tool is None or name not in allowed:
            await log("denied", error="tool not allowed in this step")
            raise ToolDenied(f"tool {name!r} is not allowed here")
        try:
            parsed = tool.input.model_validate(raw)
        except ValidationError as exc:
            await log("invalid", error=f"{exc.error_count()} invalid argument(s)")
            raise ToolDenied(f"invalid arguments for {name}") from exc
        if tool.kind == "write":
            ok, why = self._approval_matches(name, parsed)
            if not ok:
                await log("denied", error=why, a=parsed)
                raise ToolDenied(why)
        try:
            async with asyncio.timeout(tool.timeout):
                result = await tool.fn(self, parsed)
        except (NotFound, PermissionDenied) as exc:
            await log("denied", error=exc.message, a=parsed)
            raise
        except TimeoutError as exc:
            await log("timeout", error="tool timed out", a=parsed)
            raise AgentLimit("tool_timeout", f"{name} took too long") from exc
        except AppError as exc:
            await log("error", error=f"{exc.code}: {exc.message}", a=parsed)
            raise
        except Exception as exc:
            await log("error", error=type(exc).__name__, a=parsed)
            raise
        await log("ok", tool.summarize(result), a=parsed)
        return result

    def _approval_matches(self, name: str, parsed: BaseModel) -> tuple[bool, str]:
        a = self.approval
        if a is None:
            return False, "write tools need an approval"
        if a.run_id != self.run.id or a.action != name:
            return False, "approval is for a different action"
        if a.status != ApprovalStatus.APPROVED:
            return False, "approval not granted, or already used"
        if a.expires_at <= utcnow():
            return False, "approval expired"
        if a.decided_by_id != self.run.user_id:
            return False, "only the run's owner can approve"
        if payload_hash(name, parsed.model_dump(mode="json")) != a.payload_sha256:
            return False, "payload differs from what was approved"
        return True, ""

    # ── approvals ──────────────────────────────────────────────────────────
    async def propose(self, action: str, payload: BaseModel, summary: str) -> HumanApproval:
        tool = TOOLS[action]
        if tool.kind != "write":
            raise ValueError("only write tools are proposed")
        data = tool.input.model_validate(payload.model_dump(mode="json")).model_dump(mode="json")
        approval = HumanApproval(
            id=uuid.uuid4(),
            run_id=self.run.id,
            action=action,
            payload=data,
            payload_sha256=payload_hash(action, data),
            summary=summary[:300],
            requested_by_id=self.user.id,
            expires_at=utcnow() + timedelta(minutes=get_settings().approval_ttl_minutes),
        )
        self.db.add(approval)
        await self.db.flush()
        self.note(proposed=action)
        return approval

    async def close_approval(self, status: ApprovalStatus, *, result=None, error=None) -> None:
        """Record the outcome of a claimed approval (APPROVED → EXECUTED / FAILED / REJECTED)."""
        a = self.approval
        a.status = status
        a.result = _jsonable(result or {})
        a.error = (error or "")[:300] or None

    # ── model calls ────────────────────────────────────────────────────────
    async def llm(
        self,
        prompt: Prompt,
        content: str,
        schema: type[M],
        *,
        system_vars: dict | None = None,
        history: list[ChatMessage] | None = None,
        temperature: float = 0.2,
        max_output_tokens: int = 900,
    ) -> M | None:
        if self.run.input_tokens + self.run.output_tokens >= RUN_TOKEN_BUDGET:
            self.note(llm="skipped: run token budget spent")
            self._generations.append(False)
            return None
        system = prompt.template.format(**(system_vars or {}))
        req = GenerateRequest(
            system=system,
            messages=[*(history or []), ChatMessage(role="user", content=content)],
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            purpose=prompt.key,
        )
        if prompt.ref not in self.run.prompts:
            self.run.prompts = [*self.run.prompts, prompt.ref]

        async def record(op: str, attempt: ProviderAttempt, usage: Usage | None) -> None:
            self.db.add(
                LLMCall(
                    user_id=self.user.id,
                    purpose=prompt.key,
                    operation=op,
                    provider=attempt.provider,
                    model=attempt.model,
                    status=attempt.status,
                    latency_ms=attempt.latency_ms,
                    input_tokens=usage.input_tokens if usage else None,
                    output_tokens=usage.output_tokens if usage else None,
                    error=attempt.error,
                    request_id=self.run.request_id,
                    run_id=self.run.id,
                    prompt_key=prompt.key,
                    prompt_version=prompt.version,
                )
            )
            if attempt.status == "ok":
                self.run.llm_calls += 1
                if usage:
                    self.run.input_tokens += usage.input_tokens or 0
                    self.run.output_tokens += usage.output_tokens or 0

        try:
            parsed, result = await get_model_router().generate_structured(
                req, schema, recorder=record
            )
        except AllProvidersFailed:
            self.note(llm="unavailable")
            self._generations.append(False)
            return None
        self.note(llm=f"{result.provider}:{result.model}")
        self._generations.append(True)
        return parsed

    @property
    def mode(self) -> str | None:
        if not self._generations:
            return self.run.mode
        if all(self._generations):
            return "llm"
        return "fallback" if not any(self._generations) else "mixed"


# ── Lifecycle ──────────────────────────────────────────────────────────────────


async def claim_approval(
    db: AsyncSession, approval: HumanApproval, user: User, decision: str
) -> bool:
    """Atomically take a PENDING approval for the owner's decision. False if already taken.

    A second click, a replayed request or a concurrent tab finds no PENDING row and gets False,
    so an approved write can run at most once.
    """
    target = ApprovalStatus.APPROVED if decision == "approve" else ApprovalStatus.REJECTED
    res = await db.execute(
        update(HumanApproval)
        .where(
            HumanApproval.id == approval.id,
            HumanApproval.status == ApprovalStatus.PENDING,
            HumanApproval.expires_at > utcnow(),
        )
        .values(
            status=target,
            decided_by_id=user.id,
            decided_at=utcnow(),
            payload=approval.payload,
            payload_sha256=approval.payload_sha256,
        )
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    if res.rowcount != 1:
        return False
    await db.refresh(approval)
    return True


async def has_pending(db: AsyncSession, run_id: uuid.UUID) -> bool:
    return bool(
        await db.scalar(
            select(func.count(HumanApproval.id)).where(
                HumanApproval.run_id == run_id,
                HumanApproval.status == ApprovalStatus.PENDING,
                HumanApproval.expires_at > utcnow(),
            )
        )
    )


async def create_run(
    db: AsyncSession,
    *,
    workflow: str,
    user: User,
    input: dict,
    organization_id: uuid.UUID | None = None,
    subject: tuple[str, uuid.UUID] | None = None,
    request_id: str | None = None,
    parent_run_id: uuid.UUID | None = None,
) -> AgentRun:
    run = AgentRun(
        id=uuid.uuid4(),
        workflow=workflow,
        user_id=user.id,
        organization_id=organization_id,
        subject_type=subject[0] if subject else None,
        subject_id=subject[1] if subject else None,
        input=_jsonable(input),
        request_id=request_id,
        parent_run_id=parent_run_id,
    )
    db.add(run)
    await db.flush()
    return run


async def execute[S: BaseModel](
    db: AsyncSession,
    run: AgentRun,
    user: User,
    graph,
    state: S,
    *,
    approval: HumanApproval | None = None,
    max_steps: int | None = None,
) -> S:
    """Run (or resume) a compiled graph and persist the outcome on the run.

    ``max_steps`` overrides the global step limit for workflows that resume many times (the
    interview coach takes one resume per answer); the count is cumulative across resumes.
    """
    rt = Runtime(db=db, run=run, user=user, approval=approval)
    if max_steps is not None:
        rt.max_steps = max_steps
    t0 = time.perf_counter()
    run.status = AgentRunStatus.RUNNING
    try:
        result = await graph.ainvoke(
            state,
            config={"configurable": {"rt": rt}, "recursion_limit": rt.max_steps + 4},
        )
        final = type(state).model_validate(result)
    except AgentLimit as exc:
        _fail(run, exc.code, str(exc))
        final = state
    except Exception as exc:  # noqa: BLE001 - recorded on the run, surfaced as a failed run
        logger.exception("agent_run_failed", extra={"run_id": str(run.id)})
        code = getattr(exc, "code", None) or "internal_error"
        message = getattr(exc, "message", None) or "Something went wrong while running this task."
        _fail(run, str(code), str(message))
        final = state
    else:
        if await has_pending(db, run.id):
            run.status = AgentRunStatus.AWAITING_APPROVAL
        elif getattr(final, "awaiting_input", False):
            # The workflow paused for the user (the next interview answer); not finished.
            run.status = AgentRunStatus.AWAITING_INPUT
        else:
            run.status = AgentRunStatus.COMPLETED
        run.error_code = run.error_message = None
    run.mode = rt.mode
    run.state = final.model_dump(mode="json")
    run.duration_ms = (run.duration_ms or 0) + int((time.perf_counter() - t0) * 1000)
    if run.status in (AgentRunStatus.AWAITING_APPROVAL, AgentRunStatus.AWAITING_INPUT):
        run.finished_at = None
    else:
        run.finished_at = utcnow()
    await db.commit()
    return final


def _fail(run: AgentRun, code: str, message: str) -> None:
    run.status = AgentRunStatus.FAILED
    run.error_code = code[:60]
    run.error_message = message[:500]


def node(name: str, fn: Callable[[Any, Runtime], Awaitable[dict]]):
    """Adapt ``async fn(state, rt) -> update`` into a traced LangGraph node."""

    async def _node(state, config):
        rt: Runtime = config["configurable"]["rt"]
        return await rt.step(name, fn, state)

    _node.__name__ = name
    return _node


def _jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, default=str))
