"""Request/response contracts for the Phase 2 marketplace."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Money = Decimal
_CURRENCY = Field(default="USD", pattern=r"^[A-Z]{3}$")


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None = None
    total: int | None = None


def _strip(v):
    return v.strip() if isinstance(v, str) else v


def _check_range(lo, hi, label: str):
    if lo is not None and hi is not None and lo > hi:
        raise ValueError(f"Minimum {label} must not exceed the maximum.")


# ── Skills ──────────────────────────────────────────────────────────────────────


class SkillOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    slug: str
    category: str


class SkillLevel(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    level: int = Field(default=3, ge=1, le=5)


class ProfileSkillOut(SkillOut):
    level: int


class JobSkillOut(SkillOut):
    required: bool = True


# ── Profiles ────────────────────────────────────────────────────────────────────

WorkplaceT = Literal["remote", "hybrid", "onsite"]
PayPeriodT = Literal["hour", "month", "year"]


class ProfileIn(BaseModel):
    headline: str | None = Field(default=None, max_length=160)
    summary: str | None = Field(default=None, max_length=5000)
    location: str | None = Field(default=None, max_length=120)
    timezone: str | None = Field(default=None, max_length=60)
    workplace_preferences: list[WorkplaceT] = []
    open_to_freelance: bool = True
    open_to_jobs: bool = True
    availability: Literal["immediately", "two_weeks", "one_month", "not_looking"] = "immediately"
    years_experience: int | None = Field(default=None, ge=0, le=60)
    expected_pay_min: Money | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    expected_pay_max: Money | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    currency: str = _CURRENCY
    pay_period: PayPeriodT = "month"
    visibility: Literal["public", "registered", "employers", "private"] = "employers"
    links: dict[str, str] = Field(default_factory=dict)
    skills: list[SkillLevel] = Field(default_factory=list, max_length=40)

    _s = field_validator("headline", "summary", "location", "timezone")(_strip)

    @field_validator("links")
    @classmethod
    def _links(cls, v: dict[str, str]) -> dict[str, str]:
        if len(v) > 8:
            raise ValueError("Add at most 8 links.")
        for url in v.values():
            if not url.startswith(("https://", "http://")) or len(url) > 300:
                raise ValueError("Links must be full http(s) URLs.")
        return {k[:30]: u for k, u in v.items()}

    @model_validator(mode="after")
    def _range(self):
        _check_range(self.expected_pay_min, self.expected_pay_max, "pay")
        return self


class ExperienceIn(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    company: str = Field(min_length=1, max_length=160)
    location: str | None = Field(default=None, max_length=120)
    start_date: date
    end_date: date | None = None
    description: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def _dates(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("End date must be after the start date.")
        return self


class ExperienceOut(ExperienceIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


class EducationIn(BaseModel):
    institution: str = Field(min_length=2, max_length=160)
    degree: str = Field(min_length=2, max_length=120)
    field: str | None = Field(default=None, max_length=120)
    start_year: int | None = Field(default=None, ge=1950, le=2100)
    end_year: int | None = Field(default=None, ge=1950, le=2100)

    @model_validator(mode="after")
    def _years(self):
        _check_range(self.start_year, self.end_year, "year")
        return self


class EducationOut(EducationIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


class ProfileOut(BaseModel):
    user_id: uuid.UUID
    full_name: str
    headline: str | None = None
    summary: str | None = None
    location: str | None = None
    timezone: str | None = None
    workplace_preferences: list[str] = []
    open_to_freelance: bool = True
    open_to_jobs: bool = True
    availability: str = "immediately"
    years_experience: int | None = None
    expected_pay_min: Money | None = None
    expected_pay_max: Money | None = None
    currency: str = "USD"
    pay_period: str = "month"
    visibility: str = "employers"
    links: dict[str, str] = {}
    skills: list[ProfileSkillOut] = []
    experiences: list[ExperienceOut] = []
    educations: list[EducationOut] = []
    completeness: int = 0
    exists: bool = False


# ── Organizations ───────────────────────────────────────────────────────────────


class OrgPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    slug: str
    kind: str
    verification_status: str
    website: str | None = None
    industry: str | None = None
    size: str | None = None
    location: str | None = None


class OrgOut(OrgPublic):
    description: str | None = None
    role: str | None = None


class OrgCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    kind: Literal["employer", "client", "hybrid"] = "hybrid"


class OrgUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    kind: Literal["employer", "client", "hybrid"] | None = None
    website: str | None = Field(default=None, max_length=300, pattern=r"^https?://")
    description: str | None = Field(default=None, max_length=5000)
    industry: str | None = Field(default=None, max_length=80)
    size: Literal["1-10", "11-50", "51-200", "201-1000", "1000+"] | None = None
    location: str | None = Field(default=None, max_length=120)


OrgRoleT = Literal["owner", "admin", "recruiter", "client_manager", "analyst"]


class MemberOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str
    role: str
    joined_at: datetime


class MemberAdd(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    role: OrgRoleT = "recruiter"


class MemberUpdate(BaseModel):
    role: OrgRoleT


# ── Jobs ────────────────────────────────────────────────────────────────────────

EmploymentT = Literal["full_time", "part_time", "contract", "internship", "temporary"]
SeniorityT = Literal["intern", "junior", "mid", "senior", "lead", "executive"]


class JobIn(BaseModel):
    title: str = Field(min_length=4, max_length=140)
    description: str = Field(min_length=30, max_length=20000)
    employment_type: EmploymentT
    workplace: WorkplaceT
    location: str | None = Field(default=None, max_length=120)
    seniority: SeniorityT
    salary_min: Money | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    salary_max: Money | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    currency: str = _CURRENCY
    pay_period: PayPeriodT = "year"
    closes_at: datetime | None = None
    skills: list[str] = Field(default_factory=list, max_length=25)
    nice_to_have: list[str] = Field(default_factory=list, max_length=15)

    _s = field_validator("title", "description", "location")(_strip)

    @model_validator(mode="after")
    def _checks(self):
        _check_range(self.salary_min, self.salary_max, "salary")
        if self.workplace != "remote" and not self.location:
            raise ValueError("Add a location for hybrid or on-site roles.")
        return self


class JobUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=4, max_length=140)
    description: str | None = Field(default=None, min_length=30, max_length=20000)
    employment_type: EmploymentT | None = None
    workplace: WorkplaceT | None = None
    location: str | None = Field(default=None, max_length=120)
    seniority: SeniorityT | None = None
    salary_min: Money | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    salary_max: Money | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    pay_period: PayPeriodT | None = None
    closes_at: datetime | None = None
    skills: list[str] | None = Field(default=None, max_length=25)
    nice_to_have: list[str] | None = Field(default=None, max_length=15)


class SkillMatch(BaseModel):
    """Explainable, deterministic overlap between a profile and a listing (no AI)."""

    matched: list[str]
    missing: list[str]
    nice_matched: list[str] = []
    score: int  # 0-100, share of required skills covered
    explanation: str


class JobOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    employment_type: str
    workplace: str
    location: str | None
    seniority: str
    salary_min: Money | None
    salary_max: Money | None
    currency: str
    pay_period: str
    status: str
    is_demo: bool
    published_at: datetime | None
    closes_at: datetime | None
    created_at: datetime
    organization: OrgPublic
    skills: list[JobSkillOut] = []
    # Viewer-specific
    saved: bool = False
    application_stage: str | None = None
    application_id: uuid.UUID | None = None
    match: SkillMatch | None = None
    # Org-only
    quality_flags: list[dict] | None = None
    moderation_note: str | None = None
    applicant_count: int | None = None
    stage_counts: dict[str, int] | None = None
    can_manage: bool = False


class StatusChange(BaseModel):
    status: str
    reason: str | None = Field(default=None, max_length=500)


# ── Applications ────────────────────────────────────────────────────────────────


class ApplyIn(BaseModel):
    cover_letter: str | None = Field(default=None, max_length=6000)
    resume_document_id: uuid.UUID | None = None  # one of my ready CVs; None sends no file
    share_profile_consent: bool

    @field_validator("share_profile_consent")
    @classmethod
    def _consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Confirm that your profile will be shared with this employer.")
        return v


class StageEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    from_stage: str | None
    to_stage: str
    reason: str | None
    created_at: datetime
    actor_name: str | None = None


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class NoteOut(BaseModel):
    id: uuid.UUID
    body: str
    created_at: datetime
    author_name: str | None


class ApplicantSummary(BaseModel):
    user_id: uuid.UUID
    full_name: str
    headline: str | None = None
    location: str | None = None
    years_experience: int | None = None
    skills: list[str] = []


class JobBrief(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    organization: OrgPublic


class ResumeRef(BaseModel):
    id: uuid.UUID | None  # None once the candidate has deleted the file
    label: str


class ApplicationOut(BaseModel):
    id: uuid.UUID
    stage: str
    cover_letter: str | None
    resume: ResumeRef | None = None
    created_at: datetime
    stage_changed_at: datetime
    job: JobBrief
    applicant: ApplicantSummary | None = None
    match: SkillMatch | None = None
    conversation_id: uuid.UUID | None = None
    events: list[StageEventOut] = []
    notes: list[NoteOut] | None = None
    allowed_stages: list[str] = []


class StageMove(BaseModel):
    stage: Literal["in_review", "shortlisted", "interview", "offer", "hired", "rejected"]
    reason: str | None = Field(default=None, max_length=500)


# ── Projects & proposals ───────────────────────────────────────────────────────


class ProjectIn(BaseModel):
    title: str = Field(min_length=4, max_length=140)
    description: str = Field(min_length=30, max_length=20000)
    budget_type: Literal["fixed", "hourly"]
    budget_min: Money | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    budget_max: Money | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    currency: str = _CURRENCY
    duration_weeks: int | None = Field(default=None, ge=1, le=260)
    skills: list[str] = Field(default_factory=list, max_length=20)

    _s = field_validator("title", "description")(_strip)

    @model_validator(mode="after")
    def _range(self):
        _check_range(self.budget_min, self.budget_max, "budget")
        return self


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=4, max_length=140)
    description: str | None = Field(default=None, min_length=30, max_length=20000)
    budget_type: Literal["fixed", "hourly"] | None = None
    budget_min: Money | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    budget_max: Money | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    duration_weeks: int | None = Field(default=None, ge=1, le=260)
    skills: list[str] | None = Field(default=None, max_length=20)


class ProjectOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    budget_type: str
    budget_min: Money | None
    budget_max: Money | None
    currency: str
    duration_weeks: int | None
    status: str
    is_demo: bool
    published_at: datetime | None
    created_at: datetime
    organization: OrgPublic
    skills: list[SkillOut] = []
    proposal_count: int = 0
    # Viewer-specific
    proposal_status: str | None = None
    proposal_id: uuid.UUID | None = None
    match: SkillMatch | None = None
    # Org-only
    quality_flags: list[dict] | None = None
    moderation_note: str | None = None
    can_manage: bool = False


class ProposalIn(BaseModel):
    cover_letter: str = Field(min_length=50, max_length=6000)
    price: Money = Field(gt=0, max_digits=12, decimal_places=2)
    timeline_days: int = Field(ge=1, le=730)
    share_profile_consent: bool

    @field_validator("share_profile_consent")
    @classmethod
    def _consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Confirm that your profile will be shared with this client.")
        return v


class ProjectBrief(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    budget_type: str
    currency: str
    organization: OrgPublic


class ProposalOut(BaseModel):
    id: uuid.UUID
    status: str
    status_reason: str | None
    cover_letter: str
    price: Money
    timeline_days: int
    created_at: datetime
    updated_at: datetime
    project: ProjectBrief
    freelancer: ApplicantSummary | None = None
    match: SkillMatch | None = None
    conversation_id: uuid.UUID | None = None


class ProposalDecision(BaseModel):
    status: Literal["shortlisted", "accepted", "declined"]
    reason: str | None = Field(default=None, max_length=500)


# ── Messaging & notifications ──────────────────────────────────────────────────


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)

    _s = field_validator("body")(_strip)


class ChatMessageOut(BaseModel):
    id: uuid.UUID
    body: str
    created_at: datetime
    sender_id: uuid.UUID | None
    sender_name: str | None
    mine: bool


class ConversationOut(BaseModel):
    id: uuid.UUID
    subject: str
    context: Literal["application", "proposal"]
    context_id: uuid.UUID
    organization: OrgPublic
    counterpart: str
    last_message: str | None
    last_message_at: datetime
    unread: int


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    title: str
    body: str | None
    link: str | None
    read_at: datetime | None
    created_at: datetime


class MarkRead(BaseModel):
    ids: list[uuid.UUID] | None = None  # None → mark all


# ── Trust & safety ──────────────────────────────────────────────────────────────


class ReportIn(BaseModel):
    target_type: Literal["job", "project", "user", "organization", "message"]
    target_id: uuid.UUID
    reason: Literal["scam", "spam", "misleading", "discrimination", "harassment", "other"]
    details: str | None = Field(default=None, max_length=2000)


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    target_type: str
    target_id: uuid.UUID
    reason: str
    details: str | None
    status: str
    resolution: str | None
    created_at: datetime
    resolved_at: datetime | None
    target_label: str | None = None


class ReportResolve(BaseModel):
    status: Literal["actioned", "dismissed"]
    resolution: str = Field(min_length=3, max_length=2000)
    unpublish: bool = False


class ReviewDecision(BaseModel):
    decision: Literal["approve", "reject"]
    note: str | None = Field(default=None, max_length=2000)


class ReviewItem(BaseModel):
    kind: Literal["job", "project"]
    id: uuid.UUID
    title: str
    organization: OrgPublic
    quality_flags: list[dict]
    created_at: datetime
    description: str


class Overview(BaseModel):
    """Real counts for dashboards — never fabricated."""

    applications: dict[str, int] = {}
    proposals: dict[str, int] = {}
    saved_jobs: int = 0
    unread_messages: int = 0
    unread_notifications: int = 0
    profile_completeness: int = 0
    open_jobs: int | None = None
    open_projects: int | None = None
    new_applicants: int | None = None
    pending_proposals: int | None = None
    open_reports: int | None = None
    review_queue: int | None = None
