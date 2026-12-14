# ADR 0003: Provider-neutral LLM router (Gemini → OpenAI → Claude)
**Status:** Accepted

**Decision:**
- All LLM access goes through `ModelRouter`, with one adapter per official SDK.
- Generation order is configured by environment variables. The router has per-call timeouts and bounded retries, plus a circuit breaker.
- Structured output is validated with Pydantic; invalid output counts as a failure and falls through to the next provider.
- Embeddings are fixed at 768 dimensions so Gemini and OpenAI stay interchangeable.

**Why:** Gemini is the budget-friendly primary. The fallbacks are added purely through configuration. This meets the blueprint rules "do not hard-wire one LLM" and "AI outage must not stop the marketplace".
