# Nuvra — Project Guide

Everything about the platform's internals lives in this one file: architecture, decisions,
design system and database. Setup and the phase plan are in the root `README.md`.

## Contents
1. [Architecture](#1-architecture)
2. [Decisions (ADRs)](#2-decisions-adrs)
3. [Design system — "Dawnlight"](#3-design-system--dawnlight)
4. [Database](#4-database)

---

## 1. Architecture

```mermaid
flowchart LR
  B[Browser] -->|HTTPS| W[Next.js web<br/>landing · auth · app shell]
  W -->|/api/v1/* same-origin rewrite| A[FastAPI modular monolith]
  A --> P[(Neon PostgreSQL<br/>+ pgvector)]
  A --> R[(Redis)]
  A --> M[Model router]
  M --> G[Gemini] & O[OpenAI] & C[Claude]
  Q[Celery worker] --> R
  Q --> P
  Q --> M
```

### Principles
- **Modular monolith** (`app/core`, `app/models`, `app/services`, `app/api/v1`, `app/ai`, `app/worker`). Domain boundaries are folders now, services later only if measured need appears.
- **Same-origin API**: the browser only talks to Next.js; `/api/v1/*` is rewritten to FastAPI so auth cookies are first-party.
- **Core works without AI**: AI sits behind `ModelRouter`; outages return `503 ai_unavailable` from AI endpoints only.
- **Object-level authorization** on every org-owned record (see ADR 0005).
- **Search** uses Postgres full-text search (generated `tsvector` columns + GIN, `websearch_to_tsquery`, `ts_rank_cd`) with opaque cursor pagination.
- **All long-running work in Celery** (`default` and `ai` queues, late acks, time limits).

### Security baseline
| Concern | Implementation |
|---|---|
| Passwords | Argon2id (`argon2-cffi`), transparent rehash, constant-time dummy verify for unknown emails |
| Sessions | 15-min JWT access cookie + opaque 30-day refresh cookie (HttpOnly, SameSite=Lax, Secure in prod) |
| Refresh rotation | Every refresh rotates; replaying an old token revokes the session (theft detection) |
| CSRF | Double-submit cookie `nv_csrf` + `X-CSRF-Token` on every unsafe request |
| Tokens at rest | Refresh / verification / reset tokens stored only as HMAC-SHA256 digests |
| Rate limits | Redis fixed windows per IP and per email on auth, per user on AI |
| Enumeration | Generic login errors; forgot-password always returns the same message |
| Audit | `audit_logs` for registration, logins, failed logins, session changes, resets |
| Headers | nosniff, frame DENY, referrer policy, `noindex` on `/app` |
| Errors | One envelope `{error: {code, message, request_id, details}}`; no stack traces |
| Observability | JSON logs with request IDs; `llm_calls` table for provider/latency/token cost (no prompts stored) |

### Health
- `GET /api/v1/health`: liveness.
- `GET /api/v1/health/ready`: database (and migration revision), pgvector version, Redis, AI chain. Returns 503 only when the database is down.

---

## 2. Decisions (ADRs)

### ADR 0001: Modular monolith with same-origin API
**Status:** Accepted (Phase 1)

**Decision:** One FastAPI app organised by domain folders, plus one Celery worker and one Next.js app. The browser calls `/api/v1/*` on the web origin, and Next.js rewrites those calls to FastAPI.

**Why:** This is a solo capstone that needs a credible path to SaaS. Microservices would add operational cost with no measured need. A same-origin API keeps cookies first-party and needs no CORS in production.

### ADR 0002: Cookie sessions with refresh rotation and CSRF double-submit
**Status:** Accepted

**Decision:**
- A short-lived JWT access cookie, plus an opaque refresh token rotated on every use. Refresh tokens are stored hashed and reuse is detected.
- HttpOnly + SameSite=Lax cookies, with a double-submit CSRF token.
- Nothing is kept in localStorage.

**Why:** This follows the blueprint §11 guidance. Long-lived secrets never reach JavaScript, and sessions can be revoked per device.

### ADR 0003: Provider-neutral LLM router (Gemini → OpenAI → Claude)
**Status:** Accepted

**Decision:**
- All LLM access goes through `ModelRouter`, with one adapter per official SDK.
- Generation order is configured by environment variables. The router has per-call timeouts and bounded retries, plus a circuit breaker.
- Structured output is validated with Pydantic; invalid output counts as a failure and falls through to the next provider.
- Embeddings are fixed at 768 dimensions so Gemini and OpenAI stay interchangeable.

**Why:** Gemini is the budget-friendly primary. The fallbacks are added purely through configuration. This meets the blueprint rules "do not hard-wire one LLM" and "AI outage must not stop the marketplace".

### ADR 0004: Neon PostgreSQL + pgvector, Alembic-only schema changes
**Status:** Accepted

**Decision:**
- Neon is the managed Postgres. Traffic uses the pooled endpoint; migrations use the direct endpoint.
- pgvector stores embeddings, with an HNSW cosine index.
- pgAdmin 4 is for inspection only. Every schema change ships as an Alembic migration, and CI runs `alembic check` for drift.

**Why:** One database for relational data and vector data, low operational burden, and scale-to-zero for the demo phase.

### ADR 0005: Object-level, org-scoped authorization that hides existence
**Status:** Accepted (Phase 2)

**Decision:**
- Every org-owned record (job, project, application, proposal, conversation, note) is checked on the server
  against the caller's membership and role in *that* organization (`app/services/access.py`).
- Non-members get `404`, never `403`, so IDs cannot be probed. A member without the right role gets `403`.
- `applications.organization_id` is denormalised so pipeline queries filter by tenant without joins.
- Every status change, stage move, membership change and moderation decision writes an `audit_logs` row.

**Why:** Blueprint §11: tenant isolation is a release gate. Hiding existence is the safer default for a
multi-tenant marketplace.

### ADR 0006: Rule-based listing quality gate before AI
**Status:** Accepted (Phase 2)

**Decision:** `app/services/quality.py` checks each listing on create, edit and publish.
- **Blocking flags** hold the listing in `pending_review` for a moderator:
  - asking for payments, fees, gift cards or crypto
  - pushing candidates to off-platform chat
  - unrealistic pay claims
- **Warnings** are shown to the author but don't block:
  - contact details in the text
  - short description
  - missing pay
  - very wide pay range
  - shouting titles

**Why:** Scam postings are the highest-harm failure of a jobs marketplace. Deterministic rules are explainable,
testable and work without AI. Phase 4 can add a model-based check on top.

### ADR 0007: Document pipeline — scan first, OCR only when needed, the user approves every field
**Status:** Accepted (Phase 3)

**Decision:**
- **Uploads** are typed from their bytes, never from the extension. They are stored under
  server-generated keys and processed in Celery.
- **Safety:** a structural scan always runs before parsing, with ClamAV on top when configured.
  Anything with active content is quarantined.
- **Extraction:** the PDF text layer is used when it exists. OCR runs only for pages with no usable
  text, and for images.
- **OCR preprocessing (OpenCV):** projection-profile deskew, a 3×3 median, and flat-field lighting.
  Tesseract does its own binarisation. Measured on test pages (clean, noisy, shadowed):
  - An adaptive threshold lowered noisy-page confidence from 0.95 to 0.74.
  - Non-local-means denoising cost seconds per page with no gain.
- **Threads:** Tesseract runs with `OMP_THREAD_LIMIT=1`. With OpenMP threads, one page under CPU load
  took more than 200 s instead of 2.6 s.
- **Parsing** is rules plus the skills taxonomy. Each field stores a confidence and a source line,
  and nothing reaches the profile without the user accepting it.
- **Deletion** removes the file, the extracted data and the stored text. A consent-withdrawal
  record and the application's version label remain.

**Why:** Blueprint §6–§7 asks for these:
- OCR only when needed
- quarantine before processing
- confidence, manual correction and a source trace
- no fabricated résumé facts

Rules give a transparent baseline that works without any AI provider. The Phase 4 Resume
Intelligence Agent builds on these same records.

### ADR 0008: Job ingestion only from catalogued sources, after a human terms review
**Status:** Accepted (Phase 3)

**Decision:**
- **Fixed catalogue.** Sources are defined in code (`app/ingestion/catalog.py`): Remotive's
  and Arbeitnow's public APIs, plus a demo feed that makes no requests. Admins cannot enter URLs,
  so there is no SSRF surface. `sync_catalog` never changes a source's approval.
- **Approval.** Every source starts as `pending_review`. An admin must tick "I've read this
  source's current terms" to approve it. The approval is audited with who approved it and when.
- **Polite client.**
  - Honours `robots.txt` (RFC 9309) and spaces requests per source.
  - Retries 429/5xx up to three times, honouring `Retry-After` up to 60 s.
  - HTTPS only, no redirects, 8 MB cap per response.
  - On 401/403 or a robots refusal, the source is paused with a reason.
- **Per-item pipeline.** HTML is stripped (BeautifulSoup), then the item is normalised and passed
  through the same quality gate as native listings. Skills are tagged from the taxonomy.
  Items are matched on (source, external id) with a content hash: unchanged items are not
  rewritten, and cross-source duplicates (same company, similar title) are linked rather than
  shown twice. Unseen items expire.
- **Observability.** Each run stores counts (fetched, created, updated, unchanged, duplicates,
  rejected, invalid, expired, requests, bytes), up to 200 events, its duration and its error code.
  Runs are claimed atomically, so two workers never run the same import.
- **Attribution.** Partner listings show the source and link to the original. Demo listings are
  labelled and have no apply link.

**Why:** Blueprint §8 asks for ingestion that is permitted by source terms, compliant and
observable. Scraping pages whose terms forbid it is out of scope.

### ADR 0009: Job-fit model — interpretable scikit-learn baseline, versioned, with a rule fallback
**Status:** Accepted (Phase 3)

**Decision:**
- **Features.** Nine job-relevant features:
  - required and nice-to-have skill coverage, and skill level
  - TF-IDF cosine similarity between profile and listing
  - under-experience and over-experience
  - workplace, location and pay fit

  No name, age, gender, photo, nationality or school is used. `missing_required` was dropped
  because it is collinear with coverage.
- **Model.** StandardScaler + LogisticRegression. Each feature's contribution (`coef × z`) is
  exact, so "Why this?" shows what the model actually used.
- **Evaluation.**
  - Split by person, 60/20/20.
  - Regularisation is chosen on validation, and only among weights that point the expected way.
    The threshold is chosen on validation too, the model is refit on train+val, and the test
    split is evaluated once.
  - Metrics: ROC-AUC, AP, Brier, calibration, P/R/NDCG@5, and results by seniority, workplace
    and job family.
  - Baselines: random, skills only, text only, gradient boosting.
- **Data.** Until real feedback exists, training data is synthetic (`app/ml/synthetic.py`) and
  labelled as such in the model card, the admin UI and every suggestion. Platform training needs
  at least 300 feedback pairs from 30 people. Positives are apply, save and helpful; negatives
  are dismiss and not relevant.
- **Registry.** Each version is stored with its params, metrics, model card and a SHA-256 of the
  joblib artifact, which is checked before loading. At most one version is active, enforced by a
  partial unique index. Activation is audited.
- **Fallback.** With no active model, or an artifact that fails its check, suggestions use a
  labelled rule score. Suggestions show bands (strong, good, partial, low), not percentages.

**Why:** Blueprint §9 asks for one genuine ML model that is trained, evaluated, versioned and
integrated, with honest labelling of synthetic data. Gradient boosting scored slightly higher
(0.906 vs 0.901 ROC-AUC). It is shown next to logistic regression, but logistic regression
serves because its explanations are exact.

---

## 3. Design system — "Dawnlight"

One visual language for every surface: marketing, auth and the app. Tokens live in
`frontend/src/app/globals.css` (`@theme`). JSX never uses raw hex values.

### Colour
| Token | Value | Use |
|---|---|---|
| `canvas` | `#f3ede4` | page background (warm sand) |
| `surface` / `surface-2` / `surface-3` | `#fffdf9` / `#f8f3ec` / `#f1eae0` | cards, fields, insets |
| `ink` / `ink-2` / `ink-3` / `ink-4` | `#15120f` → `#b5aba0` | text hierarchy, primary buttons, dark panels |
| `ember` | `#ff5f2e` | the single brand accent: focus, highlights, CTAs on dark |
| `peach`, `dusk` | `#ffc49a`, `#a8a2da` | atmosphere only (gradients, shader, glows) |
| `success` / `warning` / `danger` | green / amber / red + `-soft` | status |

### Type
Geist (UI), **Instrument Serif italic** for one accent word per headline, Geist Mono for eyebrows and data labels.
Display headings use `text-display` (−0.045em tracking, 0.96 line height).

### Shape and depth
Radii are 12 / 16 / 22 / 28 / 36 px, and every button is a pill. Shadows are warm and low-contrast: `soft`, `lift`, `ink`, `ember`.

### Motion signatures
| Name | Where | Notes |
|---|---|---|
| **Silk Cursor** | global | A tapered ember→dusk ribbon trail on a canvas. A spring lens squashes and stretches with velocity, wraps the exact shape of buttons, blooms into labels (`data-cursor-label`) and becomes a caret in inputs. |
| **Silk Horizon** | hero, auth | A hand-written WebGL shader: layered silk dunes over still water with a reflection. The pointer lifts the silk and scrolling warms the light. |
| **Directional ink fill** | all buttons | The fill grows from the exact point the pointer entered and leaves toward the exit point. Labels roll over to a fresh copy. |
| **Focus-pull headlines** | headings | Words rise out of blur with a stagger. `*word*` renders as the serif ember accent. |
| **Spotlight tilt** | cards | A warm light follows the pointer and the card tilts in 3D, driven by CSS variables only. |
| **Velocity marquee** | landing | Accelerates, skews and reverses with scroll velocity. |
| Magnetic, shared-layout pills, stacked sticky steps, orbit, live pipeline | various | Built on Motion springs |

Accessibility:
- `prefers-reduced-motion` disables the cursor, smooth scroll and loops; the shader renders a single static frame.
- Touch devices keep native pointers.
- A visible ember focus ring, a skip link, labelled forms, `aria-live` status and a WCAG-minded contrast palette.

### Breakpoints
| Name | Min width | Target |
|---|---|---|
| base | 320 | small mobile: single column, no horizontal scroll |
| `xs` | 376 | standard mobile: side-by-side CTAs, touch targets ≥ 44px |
| `sm` | 481 | tablet portrait: 2-column grids, drawer navigation |
| `md` | 769 | laptop: full nav bar, icon-rail sidebar |
| `xl` | 1281 | large desktop: expanded, collapsible sidebar, hero preview cards |

Containers cap at 1440px.

### Honesty rules (from the blueprint)
No fake metrics, testimonials, logos or verification badges. Illustrative UI is labelled *Demo*, *Sample data* or *Sample listings*. Every company name is fictional.

---

## 4. Database

### Migration `0001_foundation`

Conventions: UUID primary keys, `timestamptz` (UTC), string enums stored as `VARCHAR` + `CHECK`,
named constraints, case-insensitive unique email index, JSONB only for metadata. All changes through Alembic.

```mermaid
erDiagram
  users ||--o{ user_sessions : has
  users ||--o{ auth_tokens : has
  users ||--o{ user_consents : records
  users ||--o{ organization_members : joins
  organizations ||--o{ organization_members : has
  users ||--o{ audit_logs : acts
  organizations ||--o{ audit_logs : scopes
  users ||--o{ llm_calls : triggers
  knowledge_documents ||--o{ knowledge_chunks : split_into
  users ||--o{ knowledge_documents : owns
  organizations ||--o{ knowledge_documents : owns

  users { uuid id PK
    varchar email "unique lower()"
    varchar full_name
    text password_hash "argon2id"
    varchar account_type "talent|employer"
    varchar platform_role "user|support|moderator|admin"
    timestamptz email_verified_at
    bool is_active
    timestamptz deleted_at }
  user_sessions { uuid id PK
    uuid user_id FK
    varchar refresh_token_hash UK
    varchar previous_token_hash
    inet ip_address
    timestamptz expires_at
    timestamptz revoked_at }
  auth_tokens { uuid id PK
    uuid user_id FK
    varchar purpose "email_verification|password_reset"
    varchar token_hash UK
    timestamptz expires_at
    timestamptz used_at }
  user_consents { uuid id PK
    uuid user_id FK
    varchar consent_type
    bool granted
    varchar policy_version }
  organizations { uuid id PK
    varchar name
    varchar slug UK
    varchar kind "employer|client|hybrid"
    varchar verification_status }
  organization_members { uuid id PK
    uuid organization_id FK
    uuid user_id FK
    varchar role "owner|admin|recruiter|client_manager|analyst" }
  audit_logs { uuid id PK
    uuid actor_user_id FK
    uuid organization_id FK
    varchar action
    jsonb metadata
    varchar request_id }
  llm_calls { uuid id PK
    varchar provider
    varchar model
    varchar status
    int latency_ms
    int input_tokens
    int output_tokens }
  knowledge_documents { uuid id PK
    uuid owner_user_id FK
    uuid organization_id FK
    varchar source_type
    varchar title }
  knowledge_chunks { uuid id PK
    uuid document_id FK
    text content
    vector embedding "768, HNSW cosine" }
```

### Migration `0002_marketplace` (Phase 2)

Money is `NUMERIC(12,2)` and serialized as a string. `jobs` and `projects` have generated, persisted `tsvector`
columns with GIN indexes. Demo rows carry `is_demo = true`, and the UI labels them "Sample".

```mermaid
erDiagram
  users ||--o| talent_profiles : has
  talent_profiles ||--o{ profile_skills : lists
  skills ||--o{ profile_skills : used_in
  users ||--o{ experiences : has
  users ||--o{ educations : has
  organizations ||--o{ jobs : posts
  jobs ||--o{ job_skills : requires
  skills ||--o{ job_skills : used_in
  users ||--o{ saved_jobs : saves
  jobs ||--o{ applications : receives
  users ||--o{ applications : submits
  applications ||--o{ application_stage_events : history
  applications ||--o{ recruiter_notes : notes
  organizations ||--o{ projects : posts
  projects ||--o{ project_skills : requires
  projects ||--o{ proposals : receives
  users ||--o{ proposals : sends
  applications ||--o| conversations : thread
  proposals ||--o| conversations : thread
  conversations ||--o{ conversation_participants : has
  conversations ||--o{ messages : has
  users ||--o{ notifications : receives
  users ||--o{ reports : files

  skills { uuid id PK
    varchar name "unique lower()"
    varchar slug UK
    varchar category
    text_array aliases }
  talent_profiles { uuid user_id PK
    varchar headline
    varchar availability
    varchar_array workplace_preferences
    numeric expected_pay_min
    varchar visibility "public|employers|private"
    jsonb links }
  profile_skills { uuid user_id FK
    uuid skill_id FK
    smallint level "1-5" }
  jobs { uuid id PK
    uuid organization_id FK
    varchar title
    varchar status "draft|pending_review|published|paused|closed|rejected"
    varchar employment_type
    varchar seniority
    varchar workplace
    numeric salary_min
    numeric salary_max
    jsonb quality_flags
    bool is_demo
    tsvector search_vector "GIN" }
  applications { uuid id PK
    uuid job_id FK
    uuid applicant_id FK
    uuid organization_id FK "denormalised"
    varchar stage "applied..hired|rejected|withdrawn"
    text cover_letter }
  application_stage_events { uuid id PK
    uuid application_id FK
    varchar from_stage
    varchar to_stage
    uuid actor_id FK }
  projects { uuid id PK
    uuid organization_id FK
    varchar status "draft|pending_review|open|in_progress|completed|cancelled|rejected"
    varchar budget_type "fixed|hourly"
    numeric budget_min
    numeric budget_max
    tsvector search_vector "GIN" }
  proposals { uuid id PK
    uuid project_id FK
    uuid freelancer_id FK
    numeric price "> 0"
    smallint timeline_days "1-730"
    varchar status }
  conversations { uuid id PK
    uuid organization_id FK
    uuid application_id UK
    uuid proposal_id UK
    timestamptz last_message_at }
  messages { uuid id PK
    uuid conversation_id FK
    uuid sender_id FK
    text body }
  notifications { uuid id PK
    uuid user_id FK
    varchar kind
    varchar link
    timestamptz read_at }
  reports { uuid id PK
    uuid reporter_id FK
    varchar target_type
    uuid target_id
    varchar status "open|actioned|dismissed" }
```

### Migration `0003_documents` (Phase 3)

Files live in object storage (local disk in development). The database keeps metadata, the
extracted text and the review state.

```mermaid
erDiagram
  users ||--o{ documents : owns
  documents ||--o{ document_processing_jobs : runs
  documents ||--o{ parsed_resume_sections : split_into
  documents ||--o{ extracted_entities : yields
  parsed_resume_sections ||--o{ extracted_entities : source_of
  users ||--o{ document_consents : records
  documents |o--o{ applications : sent_with

  documents { uuid id PK
    uuid owner_user_id FK
    varchar label "version name"
    bool is_primary "one per user (partial unique index)"
    varchar content_type "from magic bytes"
    varchar sha256
    varchar storage_key UK "server-generated"
    varchar status "uploaded|processing|ready|quarantined|failed"
    varchar scan_status "pending|clean|infected"
    jsonb scan_findings
    jsonb pages "method, OCR confidence, quality flags"
    text text_content }
  document_processing_jobs { uuid id PK
    uuid document_id FK
    varchar status
    smallint attempt
    jsonb metrics "timings, counts; never text" }
  parsed_resume_sections { uuid id PK
    uuid document_id FK
    varchar kind
    text content
    smallint page }
  extracted_entities { uuid id PK
    uuid document_id FK
    varchar entity_type
    jsonb value
    jsonb corrected_value
    text evidence "source line"
    numeric confidence "0..1"
    varchar status "pending|accepted|edited|rejected|applied" }
  document_consents { uuid id PK
    uuid user_id FK
    uuid document_id "no FK: survives deletion"
    bool granted
    varchar policy_version }
  applications { uuid resume_document_id FK "SET NULL"
    varchar resume_label "snapshot" }
```

### Migration `0004_data_ml` (Phase 3)

```mermaid
erDiagram
  ingestion_sources ||--o{ ingestion_runs : runs
  ingestion_sources ||--o{ external_jobs : supplies
  external_jobs ||--o{ external_job_skills : tagged
  skills ||--o{ external_job_skills : tags
  external_jobs |o--o{ external_jobs : duplicate_of
  users ||--o{ recommendation_events : acts
  users |o--o{ model_versions : trained_by

  ingestion_sources { uuid id PK
    varchar key UK "catalogue key"
    varchar connector
    varchar terms_url
    text terms_summary
    varchar attribution
    bool is_demo
    varchar status "pending_review|approved|paused"
    uuid approved_by_id FK
    int min_interval_minutes
    int max_items_per_run
    int request_delay_ms
    int expire_after_days }
  ingestion_runs { uuid id PK
    uuid source_id FK
    varchar trigger "manual|schedule"
    varchar status "queued|running|succeeded|partial|failed|skipped"
    jsonb counts
    jsonb events "max 200"
    int duration_ms
    varchar error_code }
  external_jobs { uuid id PK
    uuid source_id FK
    varchar external_id "UK with source_id"
    varchar url "original listing"
    varchar company_key "dedupe"
    varchar workplace
    numeric salary_min
    numeric salary_max
    varchar content_hash
    varchar status "active|hidden|duplicate|expired"
    uuid duplicate_of_id FK
    bool is_demo
    tsvector search_vector "generated, GIN" }
  external_job_skills { uuid external_job_id PK
    uuid skill_id PK }
  model_versions { uuid id PK
    varchar version UK
    varchar status "training|candidate|active|retired|failed"
    varchar dataset_kind "synthetic|platform"
    jsonb params
    jsonb metrics
    text model_card
    varchar artifact_key
    varchar artifact_sha256 }
  recommendation_events { uuid id PK
    uuid user_id FK
    varchar item_kind "job|external_job"
    uuid item_id
    varchar action "impression|open|save|apply|dismiss|helpful|not_relevant"
    varchar model_version
    int rank
    bool is_fallback }
```
