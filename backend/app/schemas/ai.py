from __future__ import annotations

from pydantic import BaseModel, Field

from app.ai.types import ProviderAttempt


class ProviderStatus(BaseModel):
    name: str
    priority: int
    model: str
    embedding_model: str | None
    configured: bool
    circuit_open: bool
    supports_embeddings: bool


class AssistRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=4000)


class CareerTip(BaseModel):
    """Structured output contract used by the Phase-1 smoke endpoint."""

    headline: str = Field(max_length=140)
    tips: list[str] = Field(min_length=1, max_length=5)
    caution: str | None = Field(default=None, max_length=300)


class AssistResponse(BaseModel):
    result: CareerTip
    provider: str
    model: str
    latency_ms: int
    attempts: list[ProviderAttempt]
    disclaimer: str = "AI-generated suggestion. Review before acting on it."
