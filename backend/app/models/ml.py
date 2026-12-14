"""Model registry and recommendation feedback.

A `ModelVersion` is one trained, evaluated artifact. At most one version per model name is active
(partial unique index). Artifacts live in object storage and are verified by SHA-256 before they
are loaded, so a swapped file is never unpickled.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import str_enum, uuid_pk


class ModelStatus(enum.StrEnum):
    TRAINING = "training"
    CANDIDATE = "candidate"  # trained and evaluated, not serving
    ACTIVE = "active"
    RETIRED = "retired"
    FAILED = "failed"


class ModelVersion(Base):
    __tablename__ = "model_versions"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(60), nullable=False)  # e.g. "job-fit"
    version: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    status: Mapped[ModelStatus] = mapped_column(
        str_enum(ModelStatus, "model_status"), nullable=False, default=ModelStatus.TRAINING
    )
    algorithm: Mapped[str | None] = mapped_column(String(120))
    # "synthetic" | "platform" — shown wherever the model's output is shown.
    dataset_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    dataset: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)  # provenance
    params: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    features: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    model_card: Mapped[str | None] = mapped_column(Text)
    artifact_key: Mapped[str | None] = mapped_column(String(300))
    artifact_sha256: Mapped[str | None] = mapped_column(String(64))
    artifact_bytes: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(String(500))
    trained_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    trained_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index(
            "uq_model_versions_one_active",
            "name",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        Index("ix_model_versions_name_created", "name", "created_at"),
    )


class RecommendationEvent(Base):
    """Impressions and explicit feedback on recommendations (future training signal)."""

    __tablename__ = "recommendation_events"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    item_kind: Mapped[str] = mapped_column(String(20), nullable=False)  # job | external_job
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    # impression | open | save | apply | dismiss | helpful | not_relevant
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(80))
    score: Mapped[float | None] = mapped_column()
    rank: Mapped[int | None] = mapped_column(Integer)
    is_fallback: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_recommendation_events_user_created", "user_id", "created_at"),
        Index("ix_recommendation_events_item", "item_kind", "item_id"),
    )
