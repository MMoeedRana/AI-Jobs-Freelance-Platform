"""Contracts for external jobs, recommendations, ingestion admin, the model registry and insights."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.marketplace import JobOut, SkillOut

# ── External jobs ──────────────────────────────────────────────────────────────


class SourceRef(BaseModel):
    key: str
    name: str
    attribution: str
    homepage_url: str
    is_demo: bool


class ExternalJobOut(BaseModel):
    id: uuid.UUID
    title: str
    company_name: str
    url: str
    location: str | None
    workplace: str
    employment_type: str | None
    seniority: str | None
    category: str | None
    salary_min: Decimal | None
    salary_max: Decimal | None
    currency: str | None
    pay_period: str | None
    description: str | None = None  # detail only
    posted_at: datetime | None
    first_seen_at: datetime
    status: str
    is_demo: bool
    skills: list[SkillOut]
    source: SourceRef


# ── Recommendations ────────────────────────────────────────────────────────────


class ReasonOut(BaseModel):
    key: str
    label: str
    text: str
    impact: Literal["up", "down"]
    contribution: float


class ModelRef(BaseModel):
    version: str | None
    dataset_kind: str | None
    fallback: bool
    notice: str
    trained_at: datetime | None = None


class FitOut(BaseModel):
    score: float
    band: Literal["strong", "good", "partial", "low"]
    band_label: str
    reasons: list[ReasonOut]
    matched: list[str]
    missing: list[str]
    nice_matched: list[str]
    model: ModelRef


class RecommendationOut(BaseModel):
    kind: Literal["job", "external_job"]
    rank: int
    job: JobOut | None = None
    external_job: ExternalJobOut | None = None
    fit: FitOut


class RecommendationsOut(BaseModel):
    items: list[RecommendationOut]
    model: ModelRef
    profile_ready: bool
    generated_at: datetime


class FitResponse(BaseModel):
    fit: FitOut | None
    model: ModelRef
    reason: str | None = None  # why there is no fit (e.g. add skills)


class FeedbackIn(BaseModel):
    kind: Literal["job", "external_job"]
    item_id: uuid.UUID
    action: Literal["open", "dismiss", "helpful", "not_relevant"]


# ── Ingestion admin ────────────────────────────────────────────────────────────


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    source_id: uuid.UUID
    source_key: str | None = None
    trigger: str
    status: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    duration_ms: int | None
    counts: dict[str, int]
    events: list[dict] = []
    error_code: str | None
    error_message: str | None


class SourceOut(BaseModel):
    id: uuid.UUID
    key: str
    name: str
    connector: str
    homepage_url: str
    terms_url: str | None
    terms_summary: str
    attribution: str
    is_demo: bool
    status: str
    status_reason: str | None
    approved_at: datetime | None
    min_interval_minutes: int
    max_items_per_run: int
    request_delay_ms: int
    last_run_at: datetime | None
    last_success_at: datetime | None
    next_run_at: datetime | None
    active_jobs: int
    total_jobs: int
    last_run: RunOut | None


class ApproveIn(BaseModel):
    terms_reviewed: bool = Field(description="Confirms the current terms were read and allow use.")
    note: str | None = Field(default=None, max_length=300)


class PauseIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


# ── Model registry ─────────────────────────────────────────────────────────────


class ModelVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    version: str
    status: str
    algorithm: str | None
    dataset_kind: str
    created_at: datetime
    trained_at: datetime | None
    activated_at: datetime | None
    error: str | None
    headline: dict = {}  # a few test metrics for the list view


class ModelVersionDetail(ModelVersionOut):
    dataset: dict
    params: dict
    features: list
    metrics: dict
    model_card: str | None
    artifact_sha256: str | None
    artifact_bytes: int | None


class TrainIn(BaseModel):
    source: Literal["synthetic", "platform"] = "synthetic"


# ── Insights (real aggregates) ─────────────────────────────────────────────────


class CountRow(BaseModel):
    label: str
    value: int


class PayRow(BaseModel):
    seniority: str
    median: float
    n: int


class Insights(BaseModel):
    generated_at: datetime
    listings: dict[str, int]  # platform, external, demo
    top_skills: list[CountRow]
    workplace: list[CountRow]
    seniority: list[CountRow]
    weekly_new: list[CountRow]
    pay_usd_month: list[PayRow]
    recommendation_feedback: list[CountRow]
    notes: list[str]
