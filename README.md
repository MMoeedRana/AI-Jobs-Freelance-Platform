# Nuvra — AI-Powered Jobs & Freelancing Platform

> **Working title.** A multi-tenant recruitment + freelance marketplace with explainable matching,
> CV intelligence and human-approved AI workflows. Built from the *Product Master Blueprint*.

**Status: Phase 3 — Data, ML & Document Intelligence (in progress)** · Phase 1 ✅ · Phase 2 ✅

| Layer | Technology |
|---|---|
| Frontend | Next.js 16 (App Router) + TypeScript, Tailwind CSS v4, Motion, Lenis |
| Backend | FastAPI + Python 3.13, Pydantic v2 |
| Database | PostgreSQL on **Neon** (managed with **pgAdmin 4**) |
| ORM / migrations | SQLAlchemy 2 (async) + Alembic |
| Vector search | pgvector (HNSW, cosine) |
| Background jobs | Redis + Celery |
| Documents | pypdf, pypdfium2, python-docx, OpenCV, Tesseract OCR; local or S3/R2 storage |
| AI | Provider adapter: **Gemini (primary) → OpenAI → Claude** fallback |

## Repository layout

```
frontend/     Next.js app — landing, auth, app shell, marketplace UI, design system
backend/      FastAPI modular monolith — auth, marketplace API, AI router, Celery worker, Alembic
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
# Backend (from the repo root). OCR needs Tesseract: apt install tesseract-ocr / brew install tesseract
cd backend
uv venv && uv pip install -r pyproject.toml --group dev
cp .env.example .env                       # point DATABASE_URL at Neon or local Postgres
.venv/bin/alembic upgrade head
.venv/bin/python -m app.scripts.seed            # skills taxonomy (add --demo for labelled sample listings)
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
| 2 | Core marketplace: profiles, orgs, jobs, projects, search, applications, proposals, messaging, admin | ✅ |
| 3 | Data, ML & documents: CV upload, OCR, parsing, skills taxonomy, scikit-learn baseline | in progress: resume centre ✅, ML baseline next |
| 4 | Agentic AI & RAG: LangGraph workflows, copilots, citations, approvals, evaluations | |
| 5 | Production readiness & launch | |

## Phase 2 — what's in it

Every journey below works end to end **without AI**. Authorization is org-scoped and object-level on
the server: someone outside a workspace gets `404`, never a hint that the record exists.

| Area | API (`/api/v1`) | Web (`/app`) |
|---|---|---|
| Talent profile | `GET/PUT /me/profile`, `/me/experiences`, `/me/educations`, `/skills?q=`, `/talent/{id}` | `/profile`, `/talent/[id]` |
| Workspaces | `/orgs`, `/orgs/{id}`, `/orgs/{id}/members` (owner/admin/recruiter/client_manager/analyst) | `/workspace` |
| Jobs | `GET /jobs` (full-text + filters, cursor pages), `/jobs/{id}`, `/jobs/{id}/save`, `/orgs/{id}/jobs`, `/jobs/{id}/publish`, `/jobs/{id}/status` | `/jobs`, `/jobs/[id]`, `/saved`, `/hiring`, `/hiring/new`, `/hiring/[id]` |
| Applications | `POST /jobs/{id}/applications`, `/me/applications`, `/applications/{id}/withdraw`, `/applications/{id}/stage`, `/applications/{id}/notes` | `/applications`, drag-and-drop pipeline in `/hiring/[id]` |
| Freelance | `GET /projects`, `/orgs/{id}/projects`, `/projects/{id}/proposals`, `/me/proposals`, `/proposals/{id}/decision` | `/projects`, `/proposals`, `/client`, `/client/[id]` |
| Messaging | `/conversations`, `/conversations/{id}/messages`, `/notifications`, `/notifications/unread-count` | `/messages`, notification bell |
| Trust & safety | `POST /reports`, `/admin/review-queue`, `/admin/{jobs\|projects}/{id}/review`, `/admin/reports` | `/admin` (moderator/admin) |

- **Listing quality gate:** listings asking candidates for fees, gift cards or crypto, pushing them off-platform, or making
  unrealistic pay claims go to `pending_review` instead of going live. Softer issues come back as warnings.
- **Skill match** is a transparent score: the share of required skills on your profile, with an explanation, never a black box.
- **Money** is `NUMERIC` in the database and serialized as a string.
- **Audit log** records every status change, stage move, membership change and moderation decision.
- **Demo data** (`seed --demo`) is flagged `is_demo` and shown with a "Sample" badge. It is refused in production.
- **Staff roles:** `python -m app.scripts.set_role you@example.com moderator` (or `admin`).

## Phase 3 — resume centre (part 1)

Upload a CV, and the worker processes it:

1. **Safety scan** before anything is parsed. Blocked: PDF JavaScript/launch actions/embedded files,
   DOCX macros/ActiveX/remote templates, zip and image bombs, and the EICAR test signature.
   With `CLAMAV_HOST` set, files are also streamed to ClamAV. Blocked files are quarantined: never
   parsed, never downloadable.
2. **Extraction.** Text PDFs are read directly. Scanned pages and photos are rendered at 300 dpi and
   cleaned with OpenCV, then read by Tesseract with a confidence per page. The OpenCV steps are
   orientation, projection-profile deskew, despeckle and flat-field lighting. Word files are read
   paragraph by paragraph, including tables.
3. **Parsing (rules + skills taxonomy).** Extracts contact details, headline, summary, skills
   (matched with aliases), roles with dates, education and years of experience. Every field keeps
   a confidence and the exact line it came from.
4. **Review.** The candidate accepts, edits or rejects each field. Only accepted fields are written
   to the profile, and nothing is duplicated.

A CV can be kept in up to 10 labelled versions, one of them primary. The apply dialog sends the
primary CV by default, and the application records which version was sent. The hiring team can
download that file. Each download is audited.

| API (`/api/v1`) | Purpose |
|---|---|
| `POST /documents` (multipart: `file`, `processing_consent`, `label`) | Upload (rate limited, 10 MB) |
| `GET /documents`, `GET /documents/{id}` | Versions; detail with pages, sections, fields, processing runs |
| `PATCH /documents/{id}`, `DELETE /documents/{id}` | Rename / make primary; delete the file and everything extracted |
| `PATCH /documents/{id}/entities/{eid}`, `POST /documents/{id}/entities/review` | Accept, reject or correct; bulk by confidence |
| `POST /documents/{id}/apply` | Write accepted fields to the profile |
| `POST /documents/{id}/reprocess`, `GET /documents/{id}/file` | Retry; download (signed URL on S3) |
| `GET /applications/{id}/resume` | The CV sent with an application (hiring roles) |

Processing runs in the Celery worker. Set `DOCUMENT_PROCESSING=inline` to process inside the API
process instead (no worker needed, handy for a quick local try). Storage is local by default; set
`STORAGE_BACKEND=s3` with `S3_*` for AWS S3 or Cloudflare R2.

See [`docs/GUIDE.md`](docs/GUIDE.md) for architecture, decisions (ADRs), the design system and the database ERD.
