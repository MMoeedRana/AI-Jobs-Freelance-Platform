# Architecture overview (Phase 1)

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

## Principles
- **Modular monolith** (`app/core`, `app/models`, `app/services`, `app/api/v1`, `app/ai`, `app/worker`). Domain boundaries are folders now, services later only if measured need appears.
- **Same-origin API**: the browser only talks to Next.js; `/api/v1/*` is rewritten to FastAPI so auth cookies are first-party.
- **Core works without AI**: AI sits behind `ModelRouter`; outages return `503 ai_unavailable` from AI endpoints only.
- **All long-running work in Celery** (`default` and `ai` queues, late acks, time limits).

## Security baseline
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

## Health
- `GET /api/v1/health`: liveness.
- `GET /api/v1/health/ready`: database (and migration revision), pgvector version, Redis, AI chain. Returns 503 only when the database is down.
