"""Indexing into the knowledge store: platform articles and opted-in CVs.

Pipeline: validated source (repo file, or a CV that already passed the document safety scan) →
normalised sections → section-aware chunks → embeddings when a provider is configured → rows
with access scope. Full-text search works without embeddings, so the assistant keeps working
offline; `backfill_embeddings` adds vectors later.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.errors import AllProvidersFailed
from app.ai.rag.articles import Article, load_articles
from app.ai.rag.chunking import Chunk, chunk_section
from app.ai.router import get_model_router
from app.ai.types import ProviderAttempt, Usage
from app.models import (
    Document,
    DocumentStatus,
    KnowledgeChunk,
    KnowledgeDocument,
    LLMCall,
    ParsedResumeSection,
)

logger = logging.getLogger("nuvra.rag")
PLATFORM_TYPES = ("help", "policy", "career_guide")
EMBED_BATCH = 32


@dataclass
class SyncResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    removed: int = 0
    chunks: int = 0
    embedded: int = 0


def embeddings_available() -> bool:
    router = get_model_router()
    return any(
        p.supports_embeddings and p.is_configured()
        for name, p in router.providers.items()
        if name in router.embedding_order
    )


async def embed_texts(
    db: AsyncSession, texts: list[str], *, user_id: uuid.UUID | None = None
) -> tuple[list[list[float]] | None, str | None]:
    """Embed in batches. Returns (None, None) when no embedding provider can answer."""
    if not texts:
        return [], None

    async def record(op: str, attempt: ProviderAttempt, _usage: Usage | None) -> None:
        db.add(
            LLMCall(
                user_id=user_id,
                purpose="rag.embed",
                operation=op,
                provider=attempt.provider,
                model=attempt.model,
                status=attempt.status,
                latency_ms=attempt.latency_ms,
                error=attempt.error,
            )
        )

    router = get_model_router()
    vectors: list[list[float]] = []
    model = None
    try:
        for i in range(0, len(texts), EMBED_BATCH):
            res = await router.embed(texts[i : i + EMBED_BATCH], recorder=record)
            vectors += res.vectors
            model = f"{res.provider}:{res.model}"
    except AllProvidersFailed:
        return None, None
    return vectors, model


async def _write_chunks(
    db: AsyncSession, kdoc: KnowledgeDocument, chunks: list[Chunk], *, embed: bool
) -> None:
    await db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == kdoc.id))
    texts = [f"{c.section}\n{c.content}" for c in chunks]
    vectors, model = (
        await embed_texts(db, texts, user_id=kdoc.owner_user_id) if embed else (None, None)
    )
    for i, c in enumerate(chunks):
        db.add(
            KnowledgeChunk(
                document_id=kdoc.id,
                chunk_index=i,
                content=c.content,
                section=c.section[:300],
                extra={"anchor": c.anchor} if c.anchor else {},
                embedding=vectors[i] if vectors else None,
                embedding_model=model if vectors else None,
            )
        )
    kdoc.chunk_count = len(chunks)
    kdoc.embedded_count = len(chunks) if vectors else 0
    kdoc.embedding_model = model if vectors else None


def article_chunks(article: Article) -> list[Chunk]:
    out: list[Chunk] = []
    for s in article.sections:
        out += chunk_section(f"{article.title} › {s.heading}", s.text, anchor=s.anchor)
    return out


async def sync_knowledge_base(db: AsyncSession, *, embed: bool = True) -> SyncResult:
    """Make the platform knowledge store match the article files (idempotent; caller commits)."""
    result = SyncResult()
    embed = embed and embeddings_available()
    articles = {a.slug: a for a in load_articles()}
    platform_docs = (
        await db.scalars(
            select(KnowledgeDocument).where(
                KnowledgeDocument.owner_user_id.is_(None),
                KnowledgeDocument.organization_id.is_(None),
                KnowledgeDocument.source_type.in_(PLATFORM_TYPES),
            )
        )
    ).all()
    existing: dict[str, KnowledgeDocument] = {}
    for doc in platform_docs:
        # Rows from retired articles, and older rows without a slug, are removed.
        if doc.slug in articles and doc.slug not in existing:
            existing[doc.slug] = doc
        else:
            await db.delete(doc)  # chunks cascade
            result.removed += 1
    await db.flush()
    for slug, art in articles.items():
        doc = existing.get(slug)
        if doc and doc.checksum == art.checksum and (doc.embedded_count or not embed):
            result.unchanged += 1
            continue
        if doc is None:
            doc = KnowledgeDocument(
                id=uuid.uuid4(), slug=slug, source_type=art.source_type, title=art.title
            )
            db.add(doc)
            await db.flush()
            result.created += 1
        elif doc.checksum != art.checksum:
            result.updated += 1
        else:
            result.unchanged += 1  # same text; only (re)trying embeddings
        doc.title, doc.summary = art.title, art.summary[:300]
        doc.source_type, doc.source_uri, doc.checksum = art.source_type, art.uri, art.checksum
        await _write_chunks(db, doc, article_chunks(art), embed=embed)
        result.chunks += doc.chunk_count
        result.embedded += doc.embedded_count
    return result


# ── CVs (opt-in per document) ──────────────────────────────────────────────────


async def cv_chunks(db: AsyncSession, doc: Document) -> list[Chunk]:
    sections = (
        await db.scalars(
            select(ParsedResumeSection)
            .where(ParsedResumeSection.document_id == doc.id)
            .order_by(ParsedResumeSection.position)
        )
    ).all()
    title = f"Your CV: {doc.label}"
    out: list[Chunk] = []
    for s in sections:
        name = (s.heading or s.kind.replace("_", " ")).strip().title()
        out += chunk_section(f"{title} › {name}", s.content, max_chars=800)
    if not out and doc.text_content:
        out = chunk_section(title, doc.text_content, max_chars=800)
    return out


async def index_cv(db: AsyncSession, doc: Document, *, embed: bool = True) -> KnowledgeDocument:
    """Index (or re-index) one of the owner's CVs for the assistant. Caller commits."""
    if doc.status != DocumentStatus.READY:
        raise ValueError("only processed, clean CVs can be indexed")
    kdoc = await db.scalar(
        select(KnowledgeDocument).where(KnowledgeDocument.source_document_id == doc.id)
    )
    if kdoc is None:
        kdoc = KnowledgeDocument(
            id=uuid.uuid4(),
            owner_user_id=doc.owner_user_id,
            source_type="resume",
            source_document_id=doc.id,
            title=f"Your CV: {doc.label}",
        )
        db.add(kdoc)
        await db.flush()
    kdoc.title = f"Your CV: {doc.label}"
    kdoc.source_uri = f"/app/cv/{doc.id}"
    await _write_chunks(db, kdoc, await cv_chunks(db, doc), embed=embed)
    return kdoc


async def remove_cv(db: AsyncSession, document_id: uuid.UUID) -> bool:
    res = await db.execute(
        delete(KnowledgeDocument).where(KnowledgeDocument.source_document_id == document_id)
    )
    return res.rowcount > 0


async def backfill_embeddings(db: AsyncSession, *, limit: int = 2000) -> int:
    """Embed chunks that were indexed while no embedding provider was available."""
    rows = (
        await db.scalars(
            select(KnowledgeChunk).where(KnowledgeChunk.embedding.is_(None)).limit(limit)
        )
    ).all()
    vectors, model = await embed_texts(db, [f"{c.section}\n{c.content}" for c in rows])
    if not vectors:
        return 0
    touched: set[uuid.UUID] = set()
    for c, v in zip(rows, vectors, strict=True):
        c.embedding, c.embedding_model = v, model
        touched.add(c.document_id)
    for kdoc in (
        await db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.id.in_(touched)))
    ).all():
        kdoc.embedded_count = kdoc.chunk_count
        kdoc.embedding_model = model
    return len(rows)
