"""Document intelligence: uploaded CVs, their processing runs, parsed sections and extracted facts.

A resume "version" is simply a resume document with a label (e.g. "Frontend roles"). One may be
primary. Applications record which version was sent (see ``Application.resume_document_id``).
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import TimestampMixin, str_enum, uuid_pk


class DocumentKind(enum.StrEnum):
    RESUME = "resume"


class DocumentStatus(enum.StrEnum):
    UPLOADED = "uploaded"  # stored, waiting for the worker
    PROCESSING = "processing"
    READY = "ready"  # extracted + parsed, waiting for the user's review
    QUARANTINED = "quarantined"  # failed the safety scan — never parsed, never served
    FAILED = "failed"


class ScanStatus(enum.StrEnum):
    PENDING = "pending"
    CLEAN = "clean"
    INFECTED = "infected"  # malware engine hit, or a blocking structural finding


class EntityType(enum.StrEnum):
    NAME = "name"
    EMAIL = "email"
    PHONE = "phone"
    LOCATION = "location"
    LINK = "link"
    HEADLINE = "headline"
    SUMMARY = "summary"
    SKILL = "skill"
    EXPERIENCE = "experience"
    EDUCATION = "education"
    YEARS_EXPERIENCE = "years_experience"


class EntityStatus(enum.StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    EDITED = "edited"  # accepted with the user's correction
    REJECTED = "rejected"
    APPLIED = "applied"  # written to the profile


class JobRunStatus(enum.StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Document(TimestampMixin, Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = uuid_pk()
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    kind: Mapped[DocumentKind] = mapped_column(
        str_enum(DocumentKind, "document_kind"), nullable=False, default=DocumentKind.RESUME
    )
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # The user's file name, sanitised and used for display only. Never part of a storage path.
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(300), nullable=False, unique=True)
    status: Mapped[DocumentStatus] = mapped_column(
        str_enum(DocumentStatus, "document_status"),
        nullable=False,
        default=DocumentStatus.UPLOADED,
    )
    scan_status: Mapped[ScanStatus] = mapped_column(
        str_enum(ScanStatus, "scan_status"), nullable=False, default=ScanStatus.PENDING
    )
    scan_engine: Mapped[str | None] = mapped_column(String(40))
    scan_findings: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    page_count: Mapped[int | None] = mapped_column(SmallInteger)
    # Per page: {page, method: text|ocr|docx, chars, ocr_confidence, quality: {...}, flags: [...]}
    pages: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    text_content: Mapped[str | None] = mapped_column(Text)
    parser_version: Mapped[str | None] = mapped_column(String(20))
    error_code: Mapped[str | None] = mapped_column(String(60))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index("ix_documents_owner_created", "owner_user_id", "created_at"),
        Index(
            "uq_documents_one_primary_resume",
            "owner_user_id",
            unique=True,
            postgresql_where=text("is_primary AND kind = 'resume'"),
        ),
        CheckConstraint("size_bytes > 0", name="size_positive"),
    )


class DocumentConsent(Base):
    """Processing consent captured at upload, and its withdrawal when the document is deleted."""

    __tablename__ = "document_consents"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # Not a foreign key, so the consent trail survives deleting the document.
    document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True, nullable=False)
    purpose: Mapped[str] = mapped_column(String(40), nullable=False)
    granted: Mapped[bool] = mapped_column(Boolean, nullable=False)
    policy_version: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class DocumentProcessingJob(Base):
    """One processing run, kept for observability and support (timings, method, failures)."""

    __tablename__ = "document_processing_jobs"

    id: Mapped[uuid.UUID] = uuid_pk()
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    status: Mapped[JobRunStatus] = mapped_column(
        str_enum(JobRunStatus, "processing_job_status"),
        nullable=False,
        default=JobRunStatus.QUEUED,
    )
    attempt: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(60))
    # Durations per step, pages by method, OCR confidence, entity counts. Never document text.
    metrics: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ParsedResumeSection(Base):
    __tablename__ = "parsed_resume_sections"

    id: Mapped[uuid.UUID] = uuid_pk()
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    heading: Mapped[str | None] = mapped_column(String(120))
    content: Mapped[str] = mapped_column(Text, nullable=False)
    page: Mapped[int | None] = mapped_column(SmallInteger)
    position: Mapped[int] = mapped_column(Integer, nullable=False)


class ExtractedEntity(Base):
    __tablename__ = "extracted_entities"

    id: Mapped[uuid.UUID] = uuid_pk()
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    section_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("parsed_resume_sections.id", ondelete="SET NULL")
    )
    entity_type: Mapped[EntityType] = mapped_column(
        str_enum(EntityType, "entity_type"), nullable=False
    )
    value: Mapped[dict] = mapped_column(JSONB, nullable=False)
    corrected_value: Mapped[dict | None] = mapped_column(JSONB)
    # The exact text the value came from: the source trace shown next to each field.
    evidence: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    page: Mapped[int | None] = mapped_column(SmallInteger)
    status: Mapped[EntityStatus] = mapped_column(
        str_enum(EntityStatus, "entity_status"), nullable=False, default=EntityStatus.PENDING
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence_range"),
        Index("ix_extracted_entities_doc_type", "document_id", "entity_type"),
    )
