# Nuvra — AI-Powered Jobs & Freelancing Platform

> **Working title.** A multi-tenant recruitment + freelance marketplace with explainable matching,
> CV intelligence and human-approved AI workflows. Built from the *Product Master Blueprint*.

**Status: Phase 1 — Product Foundation & Architecture ✅**

| Layer | Technology |
|---|---|
| Frontend | Next.js 16 (App Router) + TypeScript, Tailwind CSS v4, Motion, Lenis |
| Backend | FastAPI + Python 3.13, Pydantic v2 |
| Database | PostgreSQL on **Neon** (managed with **pgAdmin 4**) |
| ORM / migrations | SQLAlchemy 2 (async) + Alembic |
| Vector search | pgvector (HNSW, cosine) |
| Background jobs | Redis + Celery |
| AI | Provider adapter: **Gemini (primary) → OpenAI → Claude** fallback |

## Repository layout

```
frontend/     Next.js app — landing, auth, app shell, design system
backend/      FastAPI modular monolith — auth, health, AI router, Celery worker, Alembic
docs/GUIDE.md architecture, decisions (ADRs), design system, database ERD — one file
infra/        pgAdmin server config
.github/      CI (lint, types, tests, build, migration drift check)
docker-compose.yml
```

## Quick start (Docker)

```bash
cp backend/.env.example backend/.env      # add GEMINI_API_KEY (optional — the app works without AI)
docker compose up --build                   # db, redis, migrations, api, worker, web
docker compose --profile tools up pgadmin   # optional: pgAdmin 4 on http://localhost:5050
```

Web: http://localhost:3000 · API docs: http://localhost:8000/api/v1/docs · Readiness: `/api/v1/health/ready`

## Quick start (without Docker)

```bash
# Backend (from the repo root)
cd backend
uv venv && uv pip install -r pyproject.toml --group dev
cp .env.example .env                       # point DATABASE_URL at Neon or local Postgres
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload --port 8000
.venv/bin/celery -A app.worker.celery_app worker -Q default,ai -l INFO   # separate terminal

# Frontend (new terminal, from the repo root)
cd frontend
npm install
npm run dev                                 # proxies /api/v1/* to API_ORIGIN (default :8000)
```

## Neon PostgreSQL + pgAdmin 4

1. Create a Neon project and database `nuvra`. pgvector is available on Neon; migration `0001` runs
   `CREATE EXTENSION IF NOT EXISTS vector`.
2. Paste Neon's **pooled** connection string into `DATABASE_URL` exactly as shown
   (`postgresql://…-pooler…/nuvra?sslmode=require&channel_binding=require`). The API normalises it for
   asyncpg (TLS on, PgBouncer-safe statement cache off).
3. Put the **direct** (non-pooler) string in `MIGRATION_DATABASE_URL` so Alembic runs DDL outside PgBouncer.
4. pgAdmin 4 → *Register Server*: host = Neon endpoint host, port 5432, maintenance DB `nuvra`,
   SSL mode **require**. Use pgAdmin for inspection only — **all schema changes go through Alembic**.

## AI providers

Set any of `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`. Order is controlled by
`LLM_PROVIDER_ORDER` (default `gemini,openai,anthropic`). Unconfigured providers are skipped; failures,
timeouts or invalid structured output fall through to the next provider; a circuit breaker skips a
failing provider for a cooldown. Embeddings use `gemini → openai` at 768 dimensions (Claude has no
embeddings endpoint). If every provider is down, AI endpoints return `503 ai_unavailable` and the rest
of the platform keeps working.

## Tests & checks

```bash
cd backend && .venv/bin/pytest -q && .venv/bin/ruff check . && .venv/bin/alembic check
cd frontend && npm run typecheck && npm run lint && npm run build
```

## Phase plan

| Phase | Scope | State |
|---|---|---|
| 1 | Foundation: design system, landing, auth, app shell, DB + migrations, pgvector, AI router, Celery, CI, docs | ✅ |
| 2 | Core marketplace: profiles, orgs, jobs, projects, search, applications, proposals, messaging, admin | next |
| 3 | Data, ML & documents: CV upload, OCR, parsing, skills taxonomy, scikit-learn baseline | |
| 4 | Agentic AI & RAG: LangGraph workflows, copilots, citations, approvals, evaluations | |
| 5 | Production readiness & launch | |

See [`docs/GUIDE.md`](docs/GUIDE.md) for architecture, decisions (ADRs), the design system and the database ERD.
