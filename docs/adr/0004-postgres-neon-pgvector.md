# ADR 0004: Neon PostgreSQL + pgvector, Alembic-only schema changes
**Status:** Accepted

**Decision:**
- Neon is the managed Postgres. Traffic uses the pooled endpoint; migrations use the direct endpoint.
- pgvector stores embeddings, with an HNSW cosine index.
- pgAdmin 4 is for inspection only. Every schema change ships as an Alembic migration, and CI runs `alembic check` for drift.

**Why:** One database for relational data and vector data, low operational burden, and scale-to-zero for the demo phase.
