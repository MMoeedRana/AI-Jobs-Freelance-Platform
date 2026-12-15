"""Per-user AI budgets: agent runs per day and model tokens per day (UTC days).

Budgets are checked before a run starts. Tokens are summed from `llm_calls`, which stores
metadata only. When a budget is spent the workflows answer 429 `ai_budget_exceeded`; everything
that does not need a model keeps working.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import RateLimited
from app.models import AgentRun, LLMCall


def day_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(UTC)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


@dataclass
class Usage:
    runs: int
    run_limit: int
    tokens: int
    token_limit: int
    resets_at: datetime

    @property
    def exhausted(self) -> bool:
        return self.runs >= self.run_limit or self.tokens >= self.token_limit


async def usage_for(db: AsyncSession, user_id: uuid.UUID) -> Usage:
    s = get_settings()
    since = day_start()
    runs = await db.scalar(
        select(func.count(AgentRun.id)).where(
            AgentRun.user_id == user_id,
            AgentRun.created_at >= since,
            # A request the orchestrator delegates counts once; its tokens still count.
            AgentRun.parent_run_id.is_(None),
        )
    )
    tokens = await db.scalar(
        select(
            func.coalesce(
                func.sum(
                    func.coalesce(LLMCall.input_tokens, 0) + func.coalesce(LLMCall.output_tokens, 0)
                ),
                0,
            )
        ).where(LLMCall.user_id == user_id, LLMCall.created_at >= since)
    )
    return Usage(
        runs=int(runs or 0),
        run_limit=s.ai_daily_run_limit,
        tokens=int(tokens or 0),
        token_limit=s.ai_daily_token_budget,
        resets_at=since + timedelta(days=1),
    )


async def require_budget(db: AsyncSession, user_id: uuid.UUID) -> Usage:
    usage = await usage_for(db, user_id)
    if usage.exhausted:
        raise RateLimited(
            "You've used today's AI allowance. It resets at midnight UTC; "
            "everything else keeps working.",
            code="ai_budget_exceeded",
        )
    return usage
