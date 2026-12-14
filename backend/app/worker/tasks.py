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


@celery_app.task(name="documents.process", acks_late=True, max_retries=0)
def process_document(document_id: str) -> str | None:
    """Scan, extract (OCR when needed) and parse an uploaded document.

    Failures are recorded on the document, which the user can reprocess, so the task itself never
    retries.
    """
    import uuid

    from app.documents.pipeline import process_standalone

    status = asyncio.run(process_standalone(uuid.UUID(document_id)))
    return status.value if status else None


@celery_app.task(name="ingestion.run", acks_late=True, max_retries=0)
def run_ingestion(run_id: str) -> str | None:
    """Execute one queued ingestion run. Failures are recorded on the run row."""
    import uuid

    from app.db.session import standalone_session
    from app.ingestion.runner import execute_run

    async def go():
        async with standalone_session() as db:
            return await execute_run(db, uuid.UUID(run_id))

    status = asyncio.run(go())
    return status.value if status else None


@celery_app.task(name="ingestion.schedule_due")
def schedule_due_ingestion() -> int:
    """Beat: queue a run for every approved source whose minimum interval has passed."""
    from app.db.session import standalone_session
    from app.ingestion.runner import create_run, due_sources

    async def go() -> list[str]:
        async with standalone_session() as db:
            ids = [
                str((await create_run(db, s, trigger="schedule", actor_id=None)).id)
                for s in await due_sources(db)
            ]
            await db.commit()
            return ids

    ids = asyncio.run(go())
    for run_id in ids:
        run_ingestion.delay(run_id)
    return len(ids)


@celery_app.task(
    name="ml.train_job_fit", acks_late=True, max_retries=0, time_limit=1800, soft_time_limit=1700
)
def train_job_fit(version_id: str, source: str = "synthetic") -> str:
    import uuid

    from app.ml.train import InsufficientData, train_and_register

    try:
        asyncio.run(train_and_register(source=source, version_id=uuid.UUID(version_id)))
    except InsufficientData:
        return "insufficient_data"
    return "ok"
