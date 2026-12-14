"""Provider-neutral request/response contracts for the LLM layer."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class GenerateRequest(BaseModel):
    messages: list[ChatMessage]
    system: str | None = None
    temperature: float = Field(default=0.4, ge=0.0, le=1.0)
    max_output_tokens: int = Field(default=1024, ge=16, le=8192)
    # JSON schema for structured output (from a Pydantic model's model_json_schema()).
    json_schema: dict | None = None
    purpose: str = "general"


class Usage(BaseModel):
    input_tokens: int | None = None
    output_tokens: int | None = None


class GenerateResult(BaseModel):
    text: str
    provider: str
    model: str
    latency_ms: int
    usage: Usage = Usage()
    attempts: list[ProviderAttempt] = []


class EmbedResult(BaseModel):
    vectors: list[list[float]]
    provider: str
    model: str
    dimensions: int
    latency_ms: int
    attempts: list[ProviderAttempt] = []


class ProviderAttempt(BaseModel):
    provider: str
    model: str
    status: Literal["ok", "error", "skipped"]
    latency_ms: int = 0
    error: str | None = None


GenerateResult.model_rebuild()
EmbedResult.model_rebuild()
