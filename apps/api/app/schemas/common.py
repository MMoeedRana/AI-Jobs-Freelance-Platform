from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class ComponentHealth(BaseModel):
    status: Literal["ok", "degraded", "down", "not_configured"]
    latency_ms: int | None = None
    detail: str | None = None


class HealthOut(BaseModel):
    status: Literal["ok", "degraded", "down"]
    version: str
    environment: str
    components: dict[str, ComponentHealth] = {}
