from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.ai.agents.advisor import Turn


class AssistantIn(BaseModel):
    question: str = Field(min_length=3, max_length=800)
    history: list[Turn] = Field(default_factory=list, max_length=8)
    sources: list[Literal["help", "guides", "mine"]] = Field(
        default_factory=lambda: ["help", "guides"], min_length=1, max_length=3
    )


class CopilotIn(BaseModel):
    job_id: uuid.UUID
    resume_document_id: uuid.UUID | None = None
    tone: Literal["professional", "warm", "concise"] = "professional"
    highlights: str | None = Field(default=None, max_length=600)


class InterviewIn(BaseModel):
    job_id: uuid.UUID | None = None
    role: str | None = Field(default=None, min_length=2, max_length=80)
    skills: list[str] = Field(default_factory=list, max_length=8)
    focus: Literal["mixed", "behavioural", "technical"] = "mixed"
    count: int = Field(default=5, ge=3, le=6)


class InterviewAnswerIn(BaseModel):
    question_id: str = Field(pattern=r"^Q[0-9]{1,2}$")
    answer: str = Field(min_length=1, max_length=4000)


class ProposalDraftIn(BaseModel):
    project_id: uuid.UUID
    tone: Literal["professional", "warm", "concise"] = "professional"
    highlights: str | None = Field(default=None, max_length=600)


class DiscoverIn(BaseModel):
    request: str = Field(min_length=3, max_length=300)


class InsightsIn(BaseModel):
    scope: Literal["hiring", "platform"] = "hiring"
    organization_id: uuid.UUID | None = None


class AskIn(BaseModel):
    request: str = Field(min_length=3, max_length=500)
    organization_id: uuid.UUID | None = None


class ShortlistIn(BaseModel):
    job_id: uuid.UUID


class ProposeMoveIn(BaseModel):
    application_id: uuid.UUID
    stage: Literal["in_review", "shortlisted", "interview", "offer", "hired", "rejected"]
    reason: str | None = Field(default=None, max_length=500)


class DecisionIn(BaseModel):
    decision: Literal["approve", "reject"]
    # The hash of the payload the person reviewed (from ApprovalOut). Edits change the payload;
    # the server recomputes the hash after applying them.
    payload_sha256: str = Field(min_length=64, max_length=64)
    cover_letter: str | None = Field(default=None, min_length=20, max_length=6000)
    resume_document_id: uuid.UUID | None = None
    clear_resume: bool = False
    # Required to approve an application or proposal: the same confirmation as the forms.
    share_profile_consent: bool = False
    # Required to approve a proposal: the freelancer states the terms themselves.
    price: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    timeline_days: int | None = Field(default=None, ge=1, le=730)


class StepOut(BaseModel):
    seq: int
    node: str
    status: str
    started_at: datetime
    duration_ms: int
    summary: dict
    error: str | None


class ToolCallOut(BaseModel):
    step_seq: int | None
    tool: str
    kind: str
    status: str
    args: dict
    result: dict
    error: str | None
    duration_ms: int
    created_at: datetime


class ApprovalOut(BaseModel):
    id: uuid.UUID
    action: str
    summary: str
    status: str
    payload: dict | None = None  # owner only
    payload_sha256: str
    expires_at: datetime
    decided_at: datetime | None
    result: dict
    error: str | None
    created_at: datetime


class LLMCallOut(BaseModel):
    purpose: str
    operation: str
    provider: str
    model: str
    status: str
    latency_ms: int
    input_tokens: int | None
    output_tokens: int | None
    prompt: str | None
    error: str | None
    created_at: datetime


class RunBrief(BaseModel):
    id: uuid.UUID
    workflow: str
    workflow_label: str
    parent_run_id: uuid.UUID | None = None
    status: str
    mode: str | None
    subject_type: str | None
    subject_id: uuid.UUID | None
    title: str | None = None
    steps_used: int
    llm_calls: int
    input_tokens: int
    output_tokens: int
    duration_ms: int | None
    error_code: str | None
    error_message: str | None
    created_at: datetime
    finished_at: datetime | None


class RunOut(RunBrief):
    nodes: list[str]
    prompts: list[str]
    output: dict | None = None  # owner only
    steps: list[StepOut] = []
    tool_calls: list[ToolCallOut] = []
    approvals: list[ApprovalOut] = []
    llm: list[LLMCallOut] = []


class UsageOut(BaseModel):
    runs: int
    run_limit: int
    tokens: int
    token_limit: int
    resets_at: datetime


class ArticleBrief(BaseModel):
    slug: str
    title: str
    summary: str
    source_type: str
    source_label: str


class ArticleSection(BaseModel):
    heading: str
    anchor: str
    text: str


class ArticleOut(ArticleBrief):
    sections: list[ArticleSection]
    related: list[ArticleBrief] = []


class AssistantToggleIn(BaseModel):
    enabled: bool


class AIOverview(BaseModel):
    runs_by_workflow: list[dict]
    llm_by_provider: list[dict]
    approvals: dict
    tools: list[dict]
    knowledge: dict
    providers: list[dict]
    evals: dict | None
