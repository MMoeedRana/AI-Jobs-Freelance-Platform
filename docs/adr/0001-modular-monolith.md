# ADR 0001: Modular monolith with same-origin API
**Status:** Accepted (Phase 1)

**Decision:** One FastAPI app organised by domain folders, plus one Celery worker and one Next.js app. The browser calls `/api/v1/*` on the web origin, and Next.js rewrites those calls to FastAPI.

**Why:** This is a solo capstone that needs a credible path to SaaS. Microservices would add operational cost with no measured need. A same-origin API keeps cookies first-party and needs no CORS in production.
