from __future__ import annotations

import time

from fastapi import APIRouter, Response
from sqlalchemy import text

from app import __version__
from app.ai.router import get_model_router
from app.core.config import get_settings
from app.core.redis import get_redis
from app.db.session import get_engine
from app.schemas.common import ComponentHealth, HealthOut

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=HealthOut, summary="Liveness probe")
async def liveness() -> HealthOut:
    s = get_settings()
    return HealthOut(status="ok", version=__version__, environment=s.environment)


@router.get("/ready", response_model=HealthOut, summary="Readiness probe (DB, pgvector, Redis, AI)")
async def readiness(response: Response) -> HealthOut:
    s = get_settings()
    components: dict[str, ComponentHealth] = {}

    started = time.perf_counter()
    try:
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))
            ext = await conn.scalar(
                text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            )
            revision = await conn.scalar(text("SELECT version_num FROM alembic_version LIMIT 1"))
        ms = int((time.perf_counter() - started) * 1000)
        components["database"] = ComponentHealth(
            status="ok", latency_ms=ms, detail=f"migration {revision}"
        )
        components["pgvector"] = (
            ComponentHealth(status="ok", detail=f"v{ext}")
            if ext
            else ComponentHealth(status="down", detail="extension not installed")
        )
    except Exception as exc:  # noqa: BLE001
        components["database"] = ComponentHealth(status="down", detail=type(exc).__name__)
        components["pgvector"] = ComponentHealth(status="down", detail="database unreachable")

    started = time.perf_counter()
    try:
        await get_redis().ping()
        components["redis"] = ComponentHealth(
            status="ok", latency_ms=int((time.perf_counter() - started) * 1000)
        )
    except Exception as exc:  # noqa: BLE001
        components["redis"] = ComponentHealth(status="degraded", detail=type(exc).__name__)

    providers = get_model_router().status()
    configured = [p["name"] for p in providers if p["configured"] and not p["circuit_open"]]
    components["ai"] = (
        ComponentHealth(status="ok", detail=" → ".join(configured))
        if configured
        else ComponentHealth(status="not_configured", detail="core features work without AI")
    )

    if components["database"].status == "down":
        overall = "down"
        response.status_code = 503
    elif any(c.status in {"down", "degraded"} for c in components.values()):
        overall = "degraded"
    else:
        overall = "ok"
    return HealthOut(
        status=overall, version=__version__, environment=s.environment, components=components
    )
