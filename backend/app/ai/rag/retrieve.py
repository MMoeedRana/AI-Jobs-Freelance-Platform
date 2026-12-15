"""Hybrid retrieval: Postgres full-text search + pgvector, fused with reciprocal rank fusion.

Access scope is enforced inside the SQL of both searches, never after the fact:

- platform articles (help, policy, career guides): owner and organization both NULL;
- the caller's own CVs, only when the caller asked for "resume" and has switched a CV on.

There is no path to another user's or another organization's chunks.

The lexical side ORs the question's terms (stemmed by the ``english`` text-search config) to find
candidates, then re-ranks them with BM25: Postgres' own ranking has no notion of how rare a word
is, so common words ("CV", "job") would otherwise drown out the informative ones. Term and
document frequencies come from the stored tsvectors in the same scope, and matches in a section
heading count more than matches in body text. The vector side runs only when the query can be
embedded and chunks in scope have embeddings.
"""

from __future__ import annotations

import asyncio
import math
import re
import uuid
from dataclasses import dataclass, field

from sqlalchemy import TEXT, and_, exists, func, literal_column, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.rag.index import PLATFORM_TYPES, embed_texts, embeddings_available
from app.ai.safety import injection_signals
from app.models import KnowledgeChunk, KnowledgeDocument

RRF_K = 60
CANDIDATES = 24
LEXICAL_POOL = 60
BM25_K1, BM25_B, HEADING_BOOST = 1.2, 0.75, 2.0
_LEXEME = re.compile(r"'((?:[^']|'')+)':([0-9A-D,]+)")
MAX_PER_DOC = 2
_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
    "a an and are as at be been but by can could do does for from has have how i if in into is it "
    "its me my of on or our so that the their them then there these they this to was we what when "
    "where which who why will with would you your yours about should get got need want".split()
)


@dataclass
class Passage:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    source_type: str
    title: str
    section: str
    content: str
    uri: str | None
    anchor: str | None
    score: float = 0.0
    lexical_rank: int | None = None
    vector_rank: int | None = None
    signals: list[str] = field(default_factory=list)

    @property
    def link(self) -> str | None:
        if not self.uri:
            return None
        return f"{self.uri}#{self.anchor}" if self.anchor else self.uri


def query_terms(text: str, limit: int = 14) -> list[str]:
    seen: list[str] = []
    for tok in _TOKEN.findall(text.lower()):
        if len(tok) > 1 and tok not in _STOP and tok not in seen:
            seen.append(tok)
    return seen[:limit]


def parse_tsvector(text: str) -> dict[str, tuple[int, int]]:
    """'word':1A,4 … → {word: (heading_hits, body_hits)}."""
    out: dict[str, tuple[int, int]] = {}
    for word, positions in _LEXEME.findall(text or ""):
        head = body = 0
        for pos in positions.split(","):
            if pos.endswith("A"):
                head += 1
            else:
                body += 1
        out[word.replace("''", "'")] = (head, body)
    return out


async def _query_lexemes(db: AsyncSession, terms: list[str]) -> list[str]:
    raw = await db.scalar(select(func.to_tsvector("english", " ".join(terms)).cast(TEXT)))
    return list(parse_tsvector(raw or "").keys())


def bm25(
    docs: list[dict[str, tuple[int, int]]], lexemes: list[str], df: dict[str, int], n: int
) -> list[float]:
    lengths = [sum(h + b for h, b in d.values()) or 1 for d in docs]
    avg = (sum(lengths) / len(lengths)) if lengths else 1.0
    scores = []
    for d, length in zip(docs, lengths, strict=True):
        score = 0.0
        for lex in lexemes:
            if lex not in d:
                continue
            head, body = d[lex]
            tf = HEADING_BOOST * head + body
            idf = math.log(1 + (n - df.get(lex, 0) + 0.5) / (df.get(lex, 0) + 0.5))
            score += (
                idf * tf * (BM25_K1 + 1) / (tf + BM25_K1 * (1 - BM25_B + BM25_B * length / avg))
            )
        scores.append(score)
    return scores


def _scope(user_id: uuid.UUID, sources: set[str]):
    platform = [s for s in sources if s in PLATFORM_TYPES]
    conds = []
    if platform:
        conds.append(
            and_(
                KnowledgeDocument.owner_user_id.is_(None),
                KnowledgeDocument.organization_id.is_(None),
                KnowledgeDocument.source_type.in_(platform),
            )
        )
    if "resume" in sources:
        conds.append(
            and_(
                KnowledgeDocument.owner_user_id == user_id,
                KnowledgeDocument.source_type == "resume",
            )
        )
    return or_(*conds) if conds else literal_column("false")


def _base(scope):
    return (
        select(KnowledgeChunk, KnowledgeDocument)
        .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
        .where(scope)
    )


async def search(
    db: AsyncSession,
    user_id: uuid.UUID,
    query: str,
    *,
    sources: set[str],
    k: int = 6,
    use_vectors: bool = True,
) -> list[Passage]:
    scope = _scope(user_id, sources)
    found: dict[uuid.UUID, Passage] = {}

    def keep(chunk: KnowledgeChunk, kdoc: KnowledgeDocument) -> Passage:
        p = found.get(chunk.id)
        if p is None:
            p = Passage(
                chunk_id=chunk.id,
                document_id=kdoc.id,
                source_type=kdoc.source_type,
                title=kdoc.title,
                section=chunk.section or kdoc.title,
                content=chunk.content,
                uri=kdoc.source_uri,
                anchor=(chunk.extra or {}).get("anchor"),
                signals=injection_signals(chunk.content),
            )
            found[chunk.id] = p
        return p

    terms = query_terms(query)
    lexemes = await _query_lexemes(db, terms) if terms else []
    if lexemes:
        tsq = func.to_tsquery("simple", " | ".join(lexemes))
        rank = func.ts_rank_cd(KnowledgeChunk.search_vector, tsq)
        rows = (
            await db.execute(
                _base(scope)
                .add_columns(KnowledgeChunk.search_vector.cast(TEXT).label("sv_text"))
                .where(KnowledgeChunk.search_vector.op("@@")(tsq))
                .order_by(rank.desc(), KnowledgeChunk.chunk_index)
                .limit(LEXICAL_POOL)
            )
        ).all()
        if rows:
            stats = (
                await db.execute(
                    select(
                        func.count(KnowledgeChunk.id),
                        *[
                            func.count(KnowledgeChunk.id).filter(
                                KnowledgeChunk.search_vector.op("@@")(
                                    func.to_tsquery("simple", lex)
                                )
                            )
                            for lex in lexemes
                        ],
                    )
                    .select_from(KnowledgeChunk)
                    .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
                    .where(scope)
                )
            ).one()
            n, df = stats[0], dict(zip(lexemes, stats[1:], strict=True))
            scores = bm25([parse_tsvector(r[2]) for r in rows], lexemes, df, n)
            order = sorted(range(len(rows)), key=lambda i: -scores[i])[:CANDIDATES]
            for rank_no, i in enumerate(order, 1):
                chunk, kdoc, _ = rows[i]
                keep(chunk, kdoc).lexical_rank = rank_no

    if use_vectors and embeddings_available():
        has_vectors = await db.scalar(
            select(
                exists(
                    _base(scope)
                    .where(KnowledgeChunk.embedding.is_not(None))
                    .with_only_columns(KnowledgeChunk.id)
                )
            )
        )
        if has_vectors:
            try:
                vectors, _ = await asyncio.wait_for(embed_texts(db, [query], user_id=user_id), 8)
            except TimeoutError:
                vectors = None
            if vectors:
                dist = KnowledgeChunk.embedding.cosine_distance(vectors[0])
                rows = await db.execute(
                    _base(scope)
                    .where(KnowledgeChunk.embedding.is_not(None))
                    .order_by(dist)
                    .limit(CANDIDATES)
                )
                for i, (chunk, kdoc) in enumerate(rows.all(), 1):
                    keep(chunk, kdoc).vector_rank = i

    for p in found.values():
        p.score = sum(1.0 / (RRF_K + r) for r in (p.lexical_rank, p.vector_rank) if r)
        if p.signals:
            p.score *= 0.5  # suspicious passages sink, they are still shown as data
    ranked = sorted(found.values(), key=lambda p: (-p.score, p.lexical_rank or 999))
    per_doc: dict[uuid.UUID, int] = {}
    out: list[Passage] = []
    for p in ranked:
        if per_doc.get(p.document_id, 0) >= MAX_PER_DOC:
            continue
        per_doc[p.document_id] = per_doc.get(p.document_id, 0) + 1
        out.append(p)
        if len(out) >= k:
            break
    return out
