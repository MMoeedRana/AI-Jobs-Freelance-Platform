"""Processing pipeline: scan → extract (OCR if needed) → parse → store → notify.

It runs in the Celery worker (``documents.process``) or, with ``DOCUMENT_PROCESSING=inline``, in
the API process after the upload response. Each run writes a ``document_processing_jobs`` row with
timings and counts. Document text and personal data never go into logs or metrics.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
import uuid
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.documents.extract import ExtractionError, extract
from app.documents.parser import PARSER_VERSION, SkillMatcher, SkillTerm, parse_resume
from app.documents.scan import scan
from app.models import (
    Document,
    DocumentProcessingJob,
    DocumentStatus,
    EntityType,
    ExtractedEntity,
    JobRunStatus,
    ParsedResumeSection,
    ScanStatus,
    Skill,
)
from app.services.audit import audit
from app.services.notify import notify
from app.services.storage import get_storage

logger = logging.getLogger("nuvra.documents")

MAX_STORED_TEXT = 200_000

FAILURE_MESSAGES = {
    "quarantined": "This file failed our safety checks, so we didn't open it.",
    "integrity_error": "The stored file didn't match what was uploaded. Please upload it again.",
    "processing_error": "Something went wrong while reading this file. Try again in a moment.",
}


async def load_matcher(db: AsyncSession) -> SkillMatcher:
    rows = (await db.scalars(select(Skill))).all()
    return SkillMatcher(
        [
            SkillTerm(
                str(s.id), s.name, tuple({s.name.lower(), s.slug, *(a.lower() for a in s.aliases)})
            )
            for s in rows
        ]
    )


def _ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)


async def _fail(
    db: AsyncSession, doc: Document, run: DocumentProcessingJob, code: str, status: DocumentStatus
) -> None:
    doc.status = status
    doc.error_code = code
    run.status = JobRunStatus.FAILED
    run.error_code = code
    run.finished_at = datetime.now(UTC)
    notify(
        db,
        [doc.owner_user_id],
        kind="document.failed",
        title=f"We couldn't process “{doc.label}”",
        body=FAILURE_MESSAGES.get(code, "Open the Resume centre for details."),
        link=f"/app/cv/{doc.id}",
    )


async def process_document(db: AsyncSession, document_id: uuid.UUID) -> DocumentStatus | None:
    settings = get_settings()
    doc = await db.get(Document, document_id)
    if doc is None or doc.status == DocumentStatus.QUARANTINED:
        return None
    attempts = await db.scalar(
        select(func.count()).where(DocumentProcessingJob.document_id == doc.id)
    )
    run = DocumentProcessingJob(
        document_id=doc.id,
        status=JobRunStatus.RUNNING,
        attempt=(attempts or 0) + 1,
        started_at=datetime.now(UTC),
    )
    db.add(run)
    doc.status = DocumentStatus.PROCESSING
    doc.error_code = None
    await db.commit()

    metrics: dict = {}
    try:
        t = time.perf_counter()
        data = await get_storage().get(doc.storage_key)
        if hashlib.sha256(data).hexdigest() != doc.sha256:
            await _fail(db, doc, run, "integrity_error", DocumentStatus.FAILED)
            await db.commit()
            return doc.status
        metrics["read_ms"] = _ms(t)

        t = time.perf_counter()
        result = await scan(data, doc.content_type)
        metrics["scan_ms"] = _ms(t)
        doc.scan_engine = result.engine
        doc.scan_findings = result.findings
        doc.scan_status = ScanStatus.INFECTED if result.infected else ScanStatus.CLEAN
        if result.infected:
            run.metrics = metrics
            await _fail(db, doc, run, "quarantined", DocumentStatus.QUARANTINED)
            audit(
                db,
                "document.quarantined",
                actor_id=doc.owner_user_id,
                target_type="document",
                target_id=str(doc.id),
                findings=result.findings,
            )
            await db.commit()
            logger.warning("document_quarantined", extra={"document_id": str(doc.id)})
            return doc.status

        t = time.perf_counter()
        try:
            extraction = await asyncio.to_thread(
                extract,
                data,
                doc.content_type,
                max_pages=settings.upload_max_pages,
                languages=settings.ocr_languages,
            )
        except ExtractionError as exc:
            metrics["extract_ms"] = _ms(t)
            run.metrics = metrics
            await _fail(db, doc, run, exc.code, DocumentStatus.FAILED)
            await db.commit()
            return doc.status
        metrics["extract_ms"] = _ms(t)

        t = time.perf_counter()
        matcher = await load_matcher(db)
        parsed = parse_resume([(p.page, p.text) for p in extraction.pages], matcher)
        metrics["parse_ms"] = _ms(t)

        await db.execute(delete(ExtractedEntity).where(ExtractedEntity.document_id == doc.id))
        await db.execute(
            delete(ParsedResumeSection).where(ParsedResumeSection.document_id == doc.id)
        )
        section_ids: list[uuid.UUID] = []
        for position, section in enumerate(parsed.sections):
            row = ParsedResumeSection(
                document_id=doc.id,
                kind=section.kind,
                heading=section.heading[:120] if section.heading else None,
                content=section.content,
                page=section.page,
                position=position,
            )
            db.add(row)
            await db.flush()
            section_ids.append(row.id)
        index_of = {s.position: i for i, s in enumerate(parsed.sections)}
        for position, entity in enumerate(parsed.entities):
            db.add(
                ExtractedEntity(
                    document_id=doc.id,
                    section_id=section_ids[index_of[entity.section]]
                    if entity.section in index_of
                    else None,
                    entity_type=EntityType(entity.type),
                    value=entity.value,
                    evidence=entity.evidence,
                    confidence=Decimal(str(round(entity.confidence, 3))),
                    page=entity.page,
                    position=position,
                )
            )

        ocr_conf = [p.ocr_confidence for p in extraction.pages if p.ocr_confidence is not None]
        doc.pages = [p.summary() for p in extraction.pages]
        doc.page_count = len(extraction.pages)
        doc.text_content = extraction.text[:MAX_STORED_TEXT]
        doc.parser_version = PARSER_VERSION
        doc.status = DocumentStatus.READY
        doc.processed_at = datetime.now(UTC)
        metrics.update(
            pages=len(extraction.pages),
            ocr_pages=extraction.ocr_pages,
            mean_ocr_confidence=round(sum(ocr_conf) / len(ocr_conf), 3) if ocr_conf else None,
            sections=len(parsed.sections),
            entities=dict(Counter(e.type for e in parsed.entities)),
        )
        run.metrics = metrics
        run.status = JobRunStatus.SUCCEEDED
        run.finished_at = datetime.now(UTC)
        await _refresh_assistant_index(db, doc)
        notify(
            db,
            [doc.owner_user_id],
            kind="document.ready",
            title=f"“{doc.label}” is ready to review",
            body=f"We found {len(parsed.entities)} details. Check them before they go on your profile.",
            link=f"/app/cv/{doc.id}",
        )
        await db.commit()
        logger.info("document_processed", extra={"document_id": str(doc.id), **metrics})
        return doc.status
    except Exception:
        logger.exception("document_processing_error", extra={"document_id": str(document_id)})
        await db.rollback()
        doc = await db.get(Document, document_id)
        run = await db.get(DocumentProcessingJob, run.id)
        if doc is not None and run is not None:
            run.metrics = metrics
            await _fail(db, doc, run, "processing_error", DocumentStatus.FAILED)
            await db.commit()
        return DocumentStatus.FAILED


async def process_standalone(document_id: uuid.UUID) -> DocumentStatus | None:
    """For the worker: its own short-lived engine, because every task runs in a fresh event loop."""
    url, connect_args = get_settings().async_database
    engine = create_async_engine(url, connect_args=connect_args, poolclass=NullPool)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as db:
            return await process_document(db, document_id)
    finally:
        await engine.dispose()


async def _refresh_assistant_index(db, doc: Document) -> None:
    """Re-index a CV the owner switched on for the assistant (never fails processing)."""
    from app.ai.rag.index import index_cv
    from app.models import KnowledgeDocument

    try:
        exists = await db.scalar(
            select(KnowledgeDocument.id).where(KnowledgeDocument.source_document_id == doc.id)
        )
        if exists:
            await db.flush()
            await index_cv(db, doc)
    except Exception:  # noqa: BLE001
        logger.exception("assistant_reindex_failed", extra={"document_id": str(doc.id)})
