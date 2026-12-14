# ADR 0002: Cookie sessions with refresh rotation and CSRF double-submit
**Status:** Accepted

**Decision:**
- A short-lived JWT access cookie, plus an opaque refresh token rotated on every use. Refresh tokens are stored hashed and reuse is detected.
- HttpOnly + SameSite=Lax cookies, with a double-submit CSRF token.
- Nothing is kept in localStorage.

**Why:** This follows the blueprint §11 guidance. Long-lived secrets never reach JavaScript, and sessions can be revoked per device.
