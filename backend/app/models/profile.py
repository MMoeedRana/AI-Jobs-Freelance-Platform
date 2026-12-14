"""Talent profiles, skills taxonomy, experience and education."""

from __future__ import annotations

import enum
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import TimestampMixin, str_enum, uuid_pk


class Workplace(enum.StrEnum):
    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"


class PayPeriod(enum.StrEnum):
    HOUR = "hour"
    MONTH = "month"
    YEAR = "year"


class Availability(enum.StrEnum):
    IMMEDIATELY = "immediately"
    TWO_WEEKS = "two_weeks"
    ONE_MONTH = "one_month"
    NOT_LOOKING = "not_looking"


class ProfileVisibility(enum.StrEnum):
    PUBLIC = "public"
    REGISTERED = "registered"
    EMPLOYERS = "employers"
    PRIVATE = "private"


class Skill(Base):
    """Normalised skills taxonomy; aliases let "JS" resolve to "JavaScript"."""

    __tablename__ = "skills"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False, default="general")
    aliases: Mapped[list[str]] = mapped_column(ARRAY(String(80)), nullable=False, default=list)

    __table_args__ = (Index("uq_skills_name_lower", func.lower(name), unique=True),)


class TalentProfile(TimestampMixin, Base):
    __tablename__ = "talent_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    headline: Mapped[str | None] = mapped_column(String(160))
    summary: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(120))
    timezone: Mapped[str | None] = mapped_column(String(60))
    workplace_preferences: Mapped[list[str]] = mapped_column(
        ARRAY(String(16)), nullable=False, default=list
    )
    open_to_freelance: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    open_to_jobs: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    availability: Mapped[Availability] = mapped_column(
        str_enum(Availability, "availability"), nullable=False, default=Availability.IMMEDIATELY
    )
    years_experience: Mapped[int | None] = mapped_column(SmallInteger)
    expected_pay_min: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    expected_pay_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    pay_period: Mapped[PayPeriod] = mapped_column(
        str_enum(PayPeriod, "pay_period"), nullable=False, default=PayPeriod.MONTH
    )
    visibility: Mapped[ProfileVisibility] = mapped_column(
        str_enum(ProfileVisibility, "profile_visibility"),
        nullable=False,
        default=ProfileVisibility.EMPLOYERS,
    )
    links: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    __table_args__ = (
        CheckConstraint(
            "expected_pay_min IS NULL OR expected_pay_max IS NULL OR expected_pay_min <= expected_pay_max",
            name="pay_range",
        ),
        CheckConstraint(
            "years_experience IS NULL OR years_experience BETWEEN 0 AND 60", name="years"
        ),
    )


class ProfileSkill(Base):
    __tablename__ = "profile_skills"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    skill_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True
    )
    level: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=3)

    __table_args__ = (CheckConstraint("level BETWEEN 1 AND 5", name="level"),)


class Experience(Base):
    __tablename__ = "experiences"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    company: Mapped[str] = mapped_column(String(160), nullable=False)
    location: Mapped[str | None] = mapped_column(String(120))
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date)
    description: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (CheckConstraint("end_date IS NULL OR end_date >= start_date", name="dates"),)


class Education(Base):
    __tablename__ = "educations"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    institution: Mapped[str] = mapped_column(String(160), nullable=False)
    degree: Mapped[str] = mapped_column(String(120), nullable=False)
    field: Mapped[str | None] = mapped_column(String(120))
    start_year: Mapped[int | None] = mapped_column(SmallInteger)
    end_year: Mapped[int | None] = mapped_column(SmallInteger)

    __table_args__ = (
        UniqueConstraint("user_id", "institution", "degree", "start_year", name="uq_education"),
    )
