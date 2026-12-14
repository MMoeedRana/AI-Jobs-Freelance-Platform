"""External job ingestion from permitted sources (official APIs, partner feeds).

Sources are a fixed catalogue defined in code (no arbitrary URLs from the API, so no SSRF) and
must be explicitly approved by staff after a terms review before any request is made. Every run is
recorded with counts and timings so ingestion is observable.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.marketplace import EmploymentType, Seniority
from app.models.mixins import TimestampMixin, str_enum, uuid_pk
from app.models.profile import PayPeriod, Workplace


class SourceStatus(enum.StrEnum):
    PENDING_REVIEW = "pending_review"  # terms not yet reviewed: never fetched
    APPROVED = "approved"
    PAUSED = "paused"  # paused by staff, or automatically after a 401/403 or robots.txt change


class RunStatus(enum.StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    PARTIAL = "partial"  # finished, but some pages or items failed
    FAILED = "failed"
    SKIPPED = "skipped"  # compliance gate stopped it before any request


class ExternalJobStatus(enum.StrEnum):
    ACTIVE = "active"
    HIDDEN = "hidden"  # failed the listing quality gate, or hidden by staff
    DUPLICATE = "duplicate"
    EXPIRED = "expired"


class IngestionSource(TimestampMixin, Base):
    __tablename__ = "ingestion_sources"

    id: Mapped[uuid.UUID] = uuid_pk()
    key: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    connector: Mapped[str] = mapped_column(String(40), nullable=False)
    homepage_url: Mapped[str] = mapped_column(String(300), nullable=False)
    terms_url: Mapped[str | None] = mapped_column(String(300))
    terms_summary: Mapped[str] = mapped_column(Text, nullable=False)
    attribution: Mapped[str] = mapped_column(String(200), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[SourceStatus] = mapped_column(
        str_enum(SourceStatus, "source_status"), nullable=False, default=SourceStatus.PENDING_REVIEW
    )
    status_reason: Mapped[str | None] = mapped_column(String(300))
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    min_interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=360)
    max_items_per_run: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    request_delay_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=1500)
    expire_after_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"

    id: Mapped[uuid.UUID] = uuid_pk()
    source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingestion_sources.id", ondelete="CASCADE"),
        nullable=False,
    )
    trigger: Mapped[str] = mapped_column(String(20), nullable=False)  # manual | schedule
    triggered_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    status: Mapped[RunStatus] = mapped_column(
        str_enum(RunStatus, "ingestion_run_status"), nullable=False, default=RunStatus.QUEUED
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    # fetched, created, updated, unchanged, duplicates, rejected, invalid, expired,
    # requests, bytes — plain integers so the admin page and alerts can read them directly.
    counts: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # Short structured events (page fetched, item rejected + reason code). Never raw content.
    events: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    error_code: Mapped[str | None] = mapped_column(String(60))
    error_message: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (Index("ix_ingestion_runs_source_created", "source_id", "created_at"),)


EXTERNAL_SEARCH_VECTOR = (
    "setweight(to_tsvector('english'::regconfig, coalesce(title, '')), 'A') || "
    "setweight(to_tsvector('english'::regconfig, coalesce(company_name, '')), 'B') || "
    "setweight(to_tsvector('english'::regconfig, coalesce(description, '')), 'C')"
)


class ExternalJob(TimestampMixin, Base):
    """A normalised listing from an approved source. Applying happens on the source's site."""

    __tablename__ = "external_jobs"

    id: Mapped[uuid.UUID] = uuid_pk()
    source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingestion_sources.id", ondelete="CASCADE"),
        nullable=False,
    )
    external_id: Mapped[str] = mapped_column(String(200), nullable=False)
    url: Mapped[str] = mapped_column(String(600), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False)
    company_key: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    location: Mapped[str | None] = mapped_column(String(200))
    workplace: Mapped[Workplace] = mapped_column(str_enum(Workplace, "workplace"), nullable=False)
    employment_type: Mapped[EmploymentType | None] = mapped_column(
        str_enum(EmploymentType, "employment_type")
    )
    seniority: Mapped[Seniority | None] = mapped_column(str_enum(Seniority, "seniority"))
    category: Mapped[str | None] = mapped_column(String(80))
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(60)), nullable=False, default=list)
    salary_min: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    salary_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str | None] = mapped_column(String(3))
    pay_period: Mapped[PayPeriod | None] = mapped_column(str_enum(PayPeriod, "pay_period"))
    # Plain text only: source HTML is stripped during normalisation and never stored or rendered.
    description: Mapped[str] = mapped_column(Text, nullable=False)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[ExternalJobStatus] = mapped_column(
        str_enum(ExternalJobStatus, "external_job_status"),
        nullable=False,
        default=ExternalJobStatus.ACTIVE,
    )
    quality_flags: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    duplicate_of_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("external_jobs.id", ondelete="SET NULL")
    )
    duplicate_score: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed(EXTERNAL_SEARCH_VECTOR, persisted=True), nullable=True
    )

    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_external_jobs_source_item"),
        Index("ix_external_jobs_status_posted", "status", "posted_at"),
        Index("ix_external_jobs_search_vector", "search_vector", postgresql_using="gin"),
    )


class ExternalJobSkill(Base):
    __tablename__ = "external_job_skills"

    external_job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("external_jobs.id", ondelete="CASCADE"), primary_key=True
    )
    skill_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True
    )
