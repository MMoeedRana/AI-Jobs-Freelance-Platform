"""Resume centre request/response models."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field, ValidationError, field_validator, model_validator

_PARTIAL_DATE = re.compile(r"^(19|20)\d{2}(-(0[1-9]|1[0-2]))?$")


class PageInfo(BaseModel):
    page: int
    method: str
    chars: int
    ocr_confidence: float | None = None
    quality: dict = {}
    flags: list[str] = []


class EntityCounts(BaseModel):
    total: int = 0
    pending: int = 0
    accepted: int = 0
    rejected: int = 0
    applied: int = 0


class DocumentOut(BaseModel):
    id: uuid.UUID
    label: str
    is_primary: bool
    filename: str
    content_type: str
    size_bytes: int
    status: str
    scan_status: str
    error_code: str | None
    error_message: str | None = None
    page_count: int | None
    pages: list[PageInfo] = []
    counts: EntityCounts = EntityCounts()
    created_at: datetime
    processed_at: datetime | None
    assistant_enabled: bool = False


class SectionOut(BaseModel):
    id: uuid.UUID
    kind: str
    heading: str | None
    content: str
    page: int | None


class EntityOut(BaseModel):
    id: uuid.UUID
    entity_type: str
    value: dict
    corrected_value: dict | None
    evidence: str | None
    confidence: float
    page: int | None
    status: str
    section_id: uuid.UUID | None


class RunOut(BaseModel):
    id: uuid.UUID
    status: str
    attempt: int
    error_code: str | None
    started_at: datetime | None
    finished_at: datetime | None
    metrics: dict


class DocumentDetail(DocumentOut):
    scan_engine: str | None
    scan_findings: list[str]
    parser_version: str | None
    sections: list[SectionOut] = []
    entities: list[EntityOut] = []
    runs: list[RunOut] = []


class DocumentUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=80)
    is_primary: bool | None = None


class DownloadOut(BaseModel):
    url: str
    expires_in: int | None = None


# ── Corrections: one model per entity type ─────────────────────────────────────


class _NameV(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class _EmailV(BaseModel):
    email: EmailStr


class _PhoneV(BaseModel):
    phone: str = Field(min_length=6, max_length=40, pattern=r"^[+()\d][\d ().+-]*$")


class _LocationV(BaseModel):
    location: str = Field(min_length=2, max_length=120)


class _LinkV(BaseModel):
    kind: Literal["linkedin", "github", "portfolio", "other"]
    url: str = Field(min_length=4, max_length=300)

    @field_validator("url")
    @classmethod
    def _url(cls, v: str) -> str:
        v = v.strip()
        if not v.lower().startswith(("http://", "https://")):
            v = f"https://{v}"
        if not re.match(r"^https?://[^\s/$.?#][^\s]*$", v, re.I):
            raise ValueError("Enter a valid web address.")
        return v


class _HeadlineV(BaseModel):
    headline: str = Field(min_length=2, max_length=160)


class _SummaryV(BaseModel):
    summary: str = Field(min_length=10, max_length=2000)


class _SkillV(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    skill_id: str | None = None
    mentions: int | None = None


class _ExperienceV(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    company: str = Field(min_length=1, max_length=160)
    location: str | None = Field(default=None, max_length=120)
    start: str
    end: str | None = None
    current: bool = False
    description: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def _dates(self):
        for value in (self.start, self.end):
            if value is not None and not _PARTIAL_DATE.match(value):
                raise ValueError("Use dates like 2021 or 2021-03.")
        if self.current:
            self.end = None
        if self.end and self.end < self.start:
            raise ValueError("End date must be after the start date.")
        return self


class _EducationV(BaseModel):
    institution: str = Field(min_length=2, max_length=160)
    degree: str = Field(min_length=2, max_length=120)
    field: str | None = Field(default=None, max_length=120)
    start_year: int | None = Field(default=None, ge=1950, le=2100)
    end_year: int | None = Field(default=None, ge=1950, le=2100)

    @model_validator(mode="after")
    def _years(self):
        if self.start_year and self.end_year and self.end_year < self.start_year:
            raise ValueError("End year must be after the start year.")
        return self


class _YearsV(BaseModel):
    years: float = Field(ge=0, le=60)
    basis: str | None = None


VALUE_MODELS: dict[str, type[BaseModel]] = {
    "name": _NameV,
    "email": _EmailV,
    "phone": _PhoneV,
    "location": _LocationV,
    "link": _LinkV,
    "headline": _HeadlineV,
    "summary": _SummaryV,
    "skill": _SkillV,
    "experience": _ExperienceV,
    "education": _EducationV,
    "years_experience": _YearsV,
}


def validate_value(entity_type: str, value: dict[str, Any]) -> dict:
    """Validate a corrected value for its type. Raises ValueError with a readable message."""
    model = VALUE_MODELS[entity_type]
    try:
        return model.model_validate(value).model_dump(exclude_none=False)
    except ValidationError as exc:
        first = exc.errors()[0]
        loc = ".".join(str(p) for p in first.get("loc", ()))
        message = str(first.get("msg", "Invalid value")).removeprefix("Value error, ")
        raise ValueError(f"{loc}: {message}" if loc else message) from exc


def is_complete(entity_type: str, value: dict) -> bool:
    try:
        validate_value(entity_type, value)
    except ValueError:
        return False
    return True


class EntityUpdate(BaseModel):
    status: Literal["pending", "accepted", "rejected"]
    value: dict | None = None  # a correction; implies accepting it


class BulkReview(BaseModel):
    status: Literal["accepted", "rejected", "pending"]
    min_confidence: float = Field(default=0.0, ge=0, le=1)
    entity_types: list[str] | None = None


class ApplyResult(BaseModel):
    applied: dict[str, int]
    skipped: list[dict]
