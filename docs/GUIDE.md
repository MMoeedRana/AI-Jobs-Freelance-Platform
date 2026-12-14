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
