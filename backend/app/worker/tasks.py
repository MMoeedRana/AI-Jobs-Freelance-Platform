"""Background tasks. Long-running work (OCR, embeddings, ingestion, bulk email) lives here."""

from __future__ import annotations

import asyncio
import logging

from app.ai.router import get_model_router
from app.worker.celery_app import celery_app

logger = logging.getLogger("nuvra.worker")


@celery_app.task(name="system.ping")
def ping() -> str:
    return "pong"


@celery_app.task(
    name="ai.embed_texts",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=120,
    max_retries=3,
)
def embed_texts(self, texts: list[str]) -> dict:
    """Embed texts through the provider chain (Gemini → OpenAI). Used by RAG ingestion."""
    result = asyncio.run(get_model_router().embed(texts))
    logger.info("embedded", extra={"count": len(texts), "provider": result.provider})
    return {
        "provider": result.provider,
        "model": result.model,
        "dimensions": result.dimensions,
        "count": len(result.vectors),
    }
