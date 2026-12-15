"""Model router: ordered provider fallback with timeouts, retries and a circuit breaker.

Default order is ``gemini → openai → anthropic`` (configurable via LLM_PROVIDER_ORDER).
Providers without an API key are skipped, so you can start with Gemini only and add
OpenAI / Claude later purely through environment variables — no code changes.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.ai.errors import AllProvidersFailed, ProviderError
from app.ai.providers.anthropic_provider import AnthropicProvider
from app.ai.providers.base import LLMProvider
from app.ai.providers.gemini import GeminiProvider
from app.ai.providers.openai_provider import OpenAIProvider
from app.ai.types import (
    EmbedResult,
    GenerateRequest,
    GenerateResult,
    ProviderAttempt,
    Usage,
)
from app.core.config import Settings, get_settings

logger = logging.getLogger("nuvra.ai")
T = TypeVar("T", bound=BaseModel)

AttemptRecorder = Callable[[str, ProviderAttempt, Usage | None], Awaitable[None]]


@dataclass
class _Circuit:
    failures: int = 0
    opened_at: float | None = None


@dataclass
class ModelRouter:
    providers: dict[str, LLMProvider]
    order: list[str]
    embedding_order: list[str]
    embedding_dimensions: int = 768
    timeout_seconds: float = 30.0
    max_retries: int = 1
    failure_threshold: int = 3
    cooldown_seconds: float = 60.0
    recorder: AttemptRecorder | None = None
    _circuits: dict[str, _Circuit] = field(default_factory=dict)

    # ── circuit breaker ────────────────────────────────────────────────────
    def _is_open(self, name: str) -> bool:
        c = self._circuits.get(name)
        if not c or c.opened_at is None:
            return False
        if time.monotonic() - c.opened_at >= self.cooldown_seconds:
            c.opened_at, c.failures = None, 0  # half-open: allow a trial request
            return False
        return True

    def _record_failure(self, name: str) -> None:
        c = self._circuits.setdefault(name, _Circuit())
        c.failures += 1
        if c.failures >= self.failure_threshold:
            c.opened_at = time.monotonic()
            logger.warning("ai_circuit_open", extra={"provider": name})

    def _record_success(self, name: str) -> None:
        self._circuits[name] = _Circuit()

    # ── status ─────────────────────────────────────────────────────────────
    def status(self) -> list[dict]:
        out = []
        for idx, name in enumerate(self.order):
            p = self.providers.get(name)
            if not p:
                continue
            out.append(
                {
                    "name": name,
                    "priority": idx + 1,
                    "model": p.model,
                    "embedding_model": p.embedding_model,
                    "configured": p.is_configured(),
                    "circuit_open": self._is_open(name),
                    "supports_embeddings": p.supports_embeddings,
                }
            )
        return out

    def _candidates(self, order: list[str]) -> list[LLMProvider]:
        return [self.providers[n] for n in order if n in self.providers]

    async def _record(
        self,
        op: str,
        attempt: ProviderAttempt,
        usage: Usage | None,
        recorder: AttemptRecorder | None = None,
    ) -> None:
        rec = recorder or self.recorder
        if rec:
            try:
                await rec(op, attempt, usage)
            except Exception:  # noqa: BLE001 - observability must never break a request
                logger.exception("ai_record_failed")

    # ── generation ─────────────────────────────────────────────────────────
    async def generate(
        self,
        request: GenerateRequest,
        order: list[str] | None = None,
        *,
        recorder: AttemptRecorder | None = None,
    ) -> GenerateResult:
        attempts: list[ProviderAttempt] = []
        for provider in self._candidates(order if order is not None else self.order):
            if not provider.is_configured() or self._is_open(provider.name):
                attempts.append(
                    ProviderAttempt(
                        provider=provider.name,
                        model=provider.model,
                        status="skipped",
                        error="not configured" if not provider.is_configured() else "circuit open",
                    )
                )
                continue
            for try_no in range(self.max_retries + 1):
                started = time.perf_counter()
                try:
                    text, usage = await asyncio.wait_for(
                        provider.generate(request), timeout=self.timeout_seconds
                    )
                    if request.json_schema:
                        _parse_json(text, provider.name)  # validate it is JSON at all
                except (ProviderError, TimeoutError) as exc:
                    ms = int((time.perf_counter() - started) * 1000)
                    retryable = isinstance(exc, TimeoutError) or exc.retryable
                    err = "timeout" if isinstance(exc, TimeoutError) else str(exc)
                    attempt = ProviderAttempt(
                        provider=provider.name,
                        model=provider.model,
                        status="error",
                        latency_ms=ms,
                        error=err[:300],
                    )
                    attempts.append(attempt)
                    await self._record("generate", attempt, None, recorder)
                    logger.warning(
                        "ai_provider_failed", extra={"provider": provider.name, "try": try_no}
                    )
                    if not retryable or try_no >= self.max_retries:
                        self._record_failure(provider.name)
                        break
                    await asyncio.sleep(0.4 * (2**try_no))
                    continue
                ms = int((time.perf_counter() - started) * 1000)
                attempt = ProviderAttempt(
                    provider=provider.name, model=provider.model, status="ok", latency_ms=ms
                )
                attempts.append(attempt)
                await self._record("generate", attempt, usage, recorder)
                self._record_success(provider.name)
                return GenerateResult(
                    text=text,
                    provider=provider.name,
                    model=provider.model,
                    latency_ms=ms,
                    usage=usage,
                    attempts=attempts,
                )
        raise AllProvidersFailed(attempts)

    async def generate_structured(
        self,
        request: GenerateRequest,
        schema: type[T],
        *,
        recorder: AttemptRecorder | None = None,
    ) -> tuple[T, GenerateResult]:
        """Generate and validate against a Pydantic model. Invalid output → next provider."""
        request = request.model_copy(update={"json_schema": schema.model_json_schema()})
        remaining = list(self.order)
        attempts: list[ProviderAttempt] = []
        while remaining:
            try:
                result = await self.generate(request, order=remaining, recorder=recorder)
            except AllProvidersFailed as exc:
                raise AllProvidersFailed(attempts + exc.attempts) from exc
            attempts += result.attempts
            try:
                parsed = schema.model_validate(_parse_json(result.text, result.provider))
            except (ProviderError, ValidationError):
                attempts.append(
                    ProviderAttempt(
                        provider=result.provider,
                        model=result.model,
                        status="error",
                        error="output failed schema validation",
                    )
                )
                self._record_failure(result.provider)
                remaining = remaining[remaining.index(result.provider) + 1 :]
                continue
            result.attempts = attempts
            return parsed, result
        raise AllProvidersFailed(attempts)

    # ── embeddings ─────────────────────────────────────────────────────────
    async def embed(
        self, texts: list[str], *, recorder: AttemptRecorder | None = None
    ) -> EmbedResult:
        attempts: list[ProviderAttempt] = []
        for provider in self._candidates(self.embedding_order):
            model = provider.embedding_model or "-"
            if (
                not provider.supports_embeddings
                or not provider.is_configured()
                or self._is_open(provider.name)
            ):
                attempts.append(
                    ProviderAttempt(provider=provider.name, model=model, status="skipped")
                )
                continue
            started = time.perf_counter()
            try:
                vectors = await asyncio.wait_for(
                    provider.embed(texts, self.embedding_dimensions), timeout=self.timeout_seconds
                )
                if len(vectors) != len(texts) or any(
                    len(v) != self.embedding_dimensions for v in vectors
                ):
                    raise ProviderError(
                        provider.name, "unexpected embedding shape", retryable=False
                    )
            except (ProviderError, TimeoutError) as exc:
                ms = int((time.perf_counter() - started) * 1000)
                attempt = ProviderAttempt(
                    provider=provider.name,
                    model=model,
                    status="error",
                    latency_ms=ms,
                    error=str(exc)[:300] or "timeout",
                )
                attempts.append(attempt)
                await self._record("embed", attempt, None, recorder)
                self._record_failure(provider.name)
                continue
            ms = int((time.perf_counter() - started) * 1000)
            attempt = ProviderAttempt(
                provider=provider.name, model=model, status="ok", latency_ms=ms
            )
            attempts.append(attempt)
            await self._record("embed", attempt, None, recorder)
            self._record_success(provider.name)
            return EmbedResult(
                vectors=vectors,
                provider=provider.name,
                model=model,
                dimensions=self.embedding_dimensions,
                latency_ms=ms,
                attempts=attempts,
            )
        raise AllProvidersFailed(attempts)


def _parse_json(text: str, provider: str) -> dict:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned[cleaned.find("{") :] if "{" in cleaned else cleaned
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise ProviderError(provider, "invalid JSON output", retryable=False) from exc
        try:
            value = json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError as exc2:
            raise ProviderError(provider, "invalid JSON output", retryable=False) from exc2
    if not isinstance(value, dict):
        raise ProviderError(provider, "JSON output is not an object", retryable=False)
    return value


def build_providers(settings: Settings) -> dict[str, LLMProvider]:
    def secret(v):
        return v.get_secret_value() if v else None

    return {
        "gemini": GeminiProvider(
            secret(settings.gemini_api_key), settings.gemini_model, settings.gemini_embedding_model
        ),
        "openai": OpenAIProvider(
            secret(settings.openai_api_key), settings.openai_model, settings.openai_embedding_model
        ),
        "anthropic": AnthropicProvider(
            secret(settings.anthropic_api_key), settings.anthropic_model
        ),
    }


_router: ModelRouter | None = None


def get_model_router() -> ModelRouter:
    global _router
    if _router is None:
        s = get_settings()
        _router = ModelRouter(
            providers=build_providers(s),
            order=s.llm_provider_order,
            embedding_order=s.embedding_provider_order,
            embedding_dimensions=s.embedding_dimensions,
            timeout_seconds=s.llm_timeout_seconds,
            max_retries=s.llm_max_retries,
            failure_threshold=s.llm_circuit_failure_threshold,
            cooldown_seconds=s.llm_circuit_cooldown_seconds,
        )
    return _router


def set_model_router(router: ModelRouter | None) -> None:
    """Swap the process-wide router (tests and offline evaluations use a scripted provider)."""
    global _router
    _router = router
