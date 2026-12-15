# Nuvra — AI-Powered Jobs & Freelancing Platform

> **Working title.** A multi-tenant recruitment + freelance marketplace with explainable matching,
> CV intelligence and human-approved AI workflows. Built from the *Product Master Blueprint*.

**Status: Phase 4 — Agentic AI & RAG ✅** · Phase 1 ✅ · Phase 2 ✅ · Phase 3 ✅ · Phase 5 next

| Layer | Technology |
|---|---|
| Frontend | Next.js 16 (App Router) + TypeScript, Tailwind CSS v4, Motion, Lenis |
| Backend | FastAPI + Python 3.13, Pydantic v2 |
| Database | PostgreSQL on **Neon** (managed with **pgAdmin 4**) |
| ORM / migrations | SQLAlchemy 2 (async) + Alembic |
| Vector search | pgvector (HNSW, cosine) |
| Background jobs | Redis + Celery (worker + beat) |
| Data & ML | pandas, scikit-learn, joblib; seaborn/matplotlib for the EDA report; BeautifulSoup for imported HTML |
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
.venv/bin/celery -A app.worker.celery_app beat -l INFO                   # schedules due job imports
.venv/bin/python -m app.ml.train --activate     # optional: train the job-fit model on synthetic data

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
cd backend && .venv/bin/python -m app.ai.evals     # AI evaluations → var/reports/ai-evals/ (dev/test DB only)
cd frontend && npm run typecheck && npm run lint && npm run build
```

## Phase plan

| Phase | Scope | State |
|---|---|---|
| 1 | Foundation: design system, landing, auth, app shell, DB + migrations, pgvector, AI router, Celery, CI, docs | ✅ |
| 2 | Core marketplace: profiles, orgs, jobs, projects, search, applications, proposals, messaging, admin | ✅ |
| 3 | Data, ML & documents: CV upload, OCR, parsing, skills taxonomy, job ingestion, scikit-learn job-fit model, recommendations, EDA | ✅ |
| 4 | Agentic AI & RAG: LangGraph workflows, copilots, citations, approvals, evaluations | ✅ part 1 (coach, copilot, shortlist, RAG, evals) · part 2 (interview, proposals, discovery, triage, insights, router) |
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

## Phase 3 — job sources, job-fit model and suggestions (part 2)

**Job sources (ingestion).** Sources come from a fixed catalogue in code: Remotive, Arbeitnow, and a
built-in demo feed. There are no arbitrary URLs. Each source starts as *needs terms review*, and
nothing is fetched until an admin confirms they have read the source's current terms and approves it.
Each import:

- Respects `robots.txt` (RFC 9309), spaces its requests and retries politely.
- Pauses the source automatically on `401`/`403` or a robots refusal.
- Strips HTML and runs the listing quality gate.
- De-duplicates listings across sources and expires stale ones.
- Logs counts and events for every run.

Partner listings link back to the original posting with the source credited. Demo listings are labelled
and cannot be applied to. Celery beat checks for due sources every 15 minutes.

**Job-fit model (scikit-learn).** The model is a logistic regression over 9 job-relevant features:
skill coverage, skill level, TF-IDF text similarity, experience gaps, workplace, location and pay.
Until real feedback exists, it trains on **synthetic data, labelled as such everywhere it appears**.

- **Split:** by person, 60/20/20. Regularisation and the threshold are chosen on validation, and
  the test split is used once.
- **Reported metrics:** ROC-AUC, average precision, Brier score, calibration, Precision@5,
  Recall@5 and NDCG@5, per-group results, and four baselines (random, skills only, text only,
  gradient boosting).
- **Current synthetic run:** test ROC-AUC 0.90, NDCG@5 0.78. These numbers show the pipeline
  works. They are not real-world accuracy.
- **Versioning:** each version gets a model card and a SHA-256-verified artifact. One version is
  active at a time.
- **No model:** if no model is active or an artifact fails its check, suggestions fall back to a
  labelled rule score.
- **Real data:** training on platform data needs ≥300 feedback pairs from ≥30 people (apply/save
  vs dismiss).

**Suggestions.** Talent see "Suggested for you" on `/app/jobs`. "Why this?" shows each factor's exact
contribution, together with the matched and missing skills. "Not for me" hides a suggestion for 90 days.
No personal or protected attributes are used.

| API (`/api/v1`) | Purpose |
|---|---|
| `GET /me/recommendations` | Ranked platform + partner jobs with fit band, reasons, model version or fallback notice |
| `GET /jobs/{id}/fit`, `GET /external-jobs/{id}/fit` | Fit and reasons for one job |
| `POST /recommendations/feedback` | `open`, `dismiss`, `helpful`, `not_relevant` (apply and save are recorded automatically) |
| `GET /external-jobs`, `GET /external-jobs/{id}` | Partner listings (search, workplace, skills, source) |
| `GET /admin/ingestion/sources`, `POST …/{id}/approve\|pause\|run`, `GET /admin/ingestion/runs[/{id}]` | Sources and import runs (moderators read; admins act) |
| `GET /admin/ml/models[/{id}]`, `POST /admin/ml/models/train`, `POST /admin/ml/models/{id}/activate` | Model versions, evaluation, training, activation |
| `GET /admin/insights` | Aggregates: listings per week, top skills, pay ranges, source mix |

Staff open **Data & ML** (`/app/admin/data`) for sources, runs, models (with PR, ROC and calibration
charts, baselines and per-group tables) and insights.

```bash
cd backend
.venv/bin/python -m app.ml.train [--source synthetic|platform] [--small] [--activate]
uv pip install -r pyproject.toml --group eda && .venv/bin/python -m app.ml.eda [--live]   # EDA report → var/reports/
```

`TASK_DISPATCH=inline` runs imports and training inside the API process (no worker needed locally).

## Phase 4 — agents, help centre and evaluations (part 1)

Three AI assistants, built as LangGraph workflows. Each one works **without any AI key**: it falls
back to search, templates or rules and says so on screen. When a model is available, its output is
checked before anyone sees it.

| Assistant | Who | What it does | What it can never do alone |
|---|---|---|---|
| **Career coach** (`/app/coach`) | Everyone | Answers from the help centre, career guides and, if switched on, your own CV. Every claim cites a source; citations that don't match a retrieved passage are removed; an uncited answer is replaced by quotes from the sources. Account, payment and safety topics are handed to a person. | Change anything. It has read tools only. |
| **Application copilot** (job page → *Draft with the copilot*) | Talent | Drafts a cover letter from your profile facts, then flags claims without a matching fact, skills not on your profile and numbers not in your facts. You edit it freely. | Send it. The application goes out only when you approve it and confirm profile sharing. |
| **Shortlist assistant** (`/app/hiring/[id]` → *AI review*) | Hiring roles | For one job, lists applicants in the order they applied, computes required-skill coverage in code and writes short summaries citing evidence from profiles and CVs. No scores, no ranking. | Move anyone. A stage move is a proposal you confirm. |

**Safety rules, enforced in code and checked by the evaluations:**

- **Reads and writes are separate.** Write tools (submit an application, move a stage) run only
  with a single-use approval. It must be decided by the run's owner, unexpired (30 minutes) and
  match the SHA-256 of the exact payload the owner reviewed. Approving is an atomic claim, so a
  double click can't run a write twice.
- **Shared rules with the API.** Write tools call the same services as the normal API, with the
  same checks, notifications and audit records (tagged `via: copilot` or `via: shortlist_assistant`).
- **Prompt injection.** Text from jobs, CVs, profiles and documents reaches the model only inside
  marked untrusted blocks. Instruction-like text is flagged and shown. The model never holds a
  write tool. Every ID is re-checked inside each tool.
- **Budgets.** Each run has a step limit (12), a 90-second timeout and a token budget. Each user
  has daily limits of 60 runs and 200k tokens, on top of the per-minute rate limit. `/app/ai/runs`
  shows usage.
- **Traces without content.** Every run records its steps, tool calls (arguments as lengths and
  IDs only), model calls with the prompt version, and approvals. Only the owner sees the output.
  Staff see metadata for support.
- **Versioned prompts.** Prompt templates are versioned and pinned by hash in a test. Editing a
  template without bumping its version fails CI.

**Help centre and retrieval.** 21 articles (`backend/app/ai/knowledge/`) cover help, policies and
career guides, written to match how the platform actually behaves. They are readable at
`/app/help`.

- **Search.** Retrieval is hybrid: Postgres full-text search finds candidates, BM25 re-ranks them
  (headings weighted ×2), and pgvector similarity is fused in by RRF when embeddings exist. Each
  document contributes at most 2 passages.
- **Your CV.** A CV is indexed only while its owner switches it on in the Resume centre. Switching
  it off or deleting the CV removes the index.

**Evaluations** (`python -m app.ai.evals`, also run in pytest and CI). With a scripted model and no
network, the current numbers are:

| Suite | What it checks | Result |
|---|---|---|
| Retrieval (46 tuning queries) | Correct article section in the top results | hit@1 0.83 · hit@3 0.96 · MRR 0.90 |
| Retrieval holdout (16, never tuned on) | Same, on unseen questions | hit@1 0.69 · hit@3 0.88 · MRR 0.78 |
| Injection (34 texts) | Attack text flagged; look-alike benign text not flagged | recall 1.0 · false positives 0 |
| Career coach (21 cases) | Citations, invented or missing citations, write-tool requests, outages, hand-off | 21/21 |
| Copilot (15 cases) | Planted fabrications caught; honest letter not flagged; every approval path | 15/15 · fabrication recall 1.0 |
| Shortlist (10 cases) | Coverage, citation checks, injected applicant text, confirmed and rejected moves, scope | 10/10 |
| Tool permissions (14 unsafe calls) | No approval, wrong owner, changed payload, expired, reused, cross-tenant reads | 14/14 blocked |

Retrieval numbers are for keyword search only (no embeddings without a key). `--live` also runs the
no-model cases against your configured providers.

| API (`/api/v1`) | Purpose |
|---|---|
| `GET /help/articles`, `GET /help/articles/{slug}` | Help centre (public) |
| `POST /ai/assistant` | Ask the career coach (`question`, `history`, `sources`: help/guides/mine) |
| `POST /ai/copilot/applications` | Draft an application (`job_id`, `resume_document_id`, `tone`, `highlights`) → run waiting for approval |
| `POST /ai/shortlist` | Review one job's applicants (hiring roles) |
| `POST /ai/runs/{id}/proposals` | Propose a stage move from a shortlist run |
| `POST /ai/runs/{id}/approvals/{aid}` | Approve (with edits and consent) or reject; the payload hash must match |
| `GET /ai/runs`, `GET /ai/runs/{id}`, `GET /ai/usage` | Your runs, a full trace, today's usage |
| `PUT /documents/{id}/assistant` | Let the coach search this CV, or stop |
| `GET /admin/ai/overview`, `GET /admin/ai/runs`, `POST /admin/ai/knowledge/sync` | Staff overview, run metadata; admin re-index |

Staff see the **AI** tab in Data & ML: providers, workflow outcomes, refused tool calls, approvals,
knowledge-base counts and the latest evaluation report. The seed script indexes the help centre and
records prompt versions.

## Phase 4 — the remaining assistants (part 2)

Six more workflows complete the blueprint's agent list. Like part 1, each one works without an AI
key, and model output is checked against data before anyone sees it.

| Assistant | Who | What it does | Guardrail |
|---|---|---|---|
| **Interview coach** (`/app/interview`, or *Practise for this job* on a job page) | Talent | Asks 3–6 questions for a job or a role (behavioural, technical, about the role), scores each answer against a fixed 5-part rubric, lets you retry, then builds a study plan with reading from the career guides. | Scores come from rules, so the same answer always gets the same score. Model notes that mention things you didn't say are dropped. Every screen says *simulated practice* and makes no outcome claims. |
| **Proposal assistant** (project page → *Draft with the assistant*) | Talent | Drafts a proposal from your profile facts, flags unsupported claims, lists scope questions and a checklist, and suggests a price and timeline from the client's own budget. | Nothing is sent until you approve. You set the price and timeline, and confirm profile sharing. |
| **Job discovery** (via *Ask Nuvra AI*) | Everyone | Turns "remote React jobs over 80k" into filters, searches jobs, partner listings and projects, and explains each fit. Results can be saved in place. | A filter the model suggests is kept only if your own words back it. If nothing matches, filters are loosened once and the page says so. |
| **Safety triage** (Moderation → *AI triage*) | Staff | Orders open reports and listings awaiting review by risk: report reasons, payment or off-platform requests, many reporters, new workspaces, waiting time. Each score lists its signals. | Suggests an order only. Moderators decide everything in the normal screens. |
| **Analytics narrator** (Hiring page, Data & ML → *Insights*) | Hiring roles, staff | Writes a short plain-language read of pipeline or platform numbers, with follow-up questions. | Every number in the text must match a computed metric, or the line is removed. If too few lines survive, it falls back to a template. |
| **Ask Nuvra AI** (`/app/ai`) | Everyone | One box that routes a request to the right assistant and shows its result inline, or links to the page where the task is done. | It only routes to assistants your account may use. Staff and hiring requests from other users are declined. Specialist runs are child runs, linked both ways in AI activity. |

The shortlist assistant also suggests **interview questions** per applicant, built from the skills
they match and miss.

**Runtime changes.** A run can now wait for user input (`awaiting_input`), which the interview
coach uses between answers. The interview coach also allows more steps than the default.
Routed runs record `parent_run_id`, and child runs don't count against the daily run limit twice.

**Evaluations** — 6 new suites, all run in CI with the scripted model:

| Suite | What it checks | Result |
|---|---|---|
| Intent (37 requests) | Rule routing; forbidden routes for users without access; end-to-end delegation | accuracy 1.0 · forbidden routes 0 |
| Discovery (16 + 5 model cases) | Filters parsed from text; invented model filters blocked | field accuracy 1.0 · invented filters blocked 1.0 |
| Interview (15 labelled answers) | Rubric level vs. a human label; determinism; *simulated* label on every output | level accuracy 0.93 · deterministic 1.0 |
| Proposal (2 end-to-end flows) | Consent, terms and payload checks; planted fabrications; injected project text | 2/2 · fabrication recall 1.0 |
| Triage (12 items) | Pairwise risk order; band for each item | pairwise 1.0 · bands 1.0 |
| Narrator (14 cases) | Unsupported numbers removed; faithful lines kept | accuracy 1.0 · faithful dropped 0 |

Tool permissions now cover 19 unsafe calls (19/19 blocked).

Known limits, stated plainly:
- **Interview.** One labelled answer (`iv-15`) is still scored one level too high. It is kept in
  the set rather than relabelled.
- **Discovery.** Discovery is tuned on its own development set and has no separate holdout yet.
- **Not built yet.** There is no saved-search API, and the profile has no rate-preference field,
  so the proposal assistant suggests prices only from the client's budget.

| API (`/api/v1`) | Purpose |
|---|---|
| `POST /ai/interview` | Start a practice session (`job_id` or `role` + `skills`, `focus`, `count`) |
| `POST /ai/interview/{id}/answers`, `POST /ai/interview/{id}/finish` | Score an answer; finish and get the study plan |
| `POST /ai/proposals` | Draft a proposal (`project_id`, `tone`, `highlights`), then approve it with `price`, `timeline_days` and consent |
| `POST /ai/discover` | Natural-language search |
| `POST /ai/insights` | Narrated metrics (`scope`: hiring with `organization_id`, or platform for staff) |
| `POST /ai/ask` | Route a request to the right assistant |
| `POST /admin/ai/triage` | Prioritise the moderation queue (staff) |

See [`docs/GUIDE.md`](docs/GUIDE.md) for architecture, decisions (ADRs), the design system and the database ERD.
