"""A polite HTTP client for ingestion: robots.txt, spacing, retries, size caps and counters."""

from __future__ import annotations

import asyncio
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from app.core.config import get_settings

MAX_RESPONSE_BYTES = 8 * 1024 * 1024


class SourceBlocked(Exception):
    """Robots.txt disallows us, or the source refused access (401/403). Pause the source."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class FetchError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class PoliteClient:
    def __init__(
        self,
        *,
        delay_ms: int,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 20.0,
    ) -> None:
        settings = get_settings()
        self.user_agent = settings.ingestion_user_agent
        self.delay = delay_ms / 1000
        self.client = httpx.AsyncClient(
            transport=transport,
            timeout=timeout,
            follow_redirects=False,
            headers={"User-Agent": self.user_agent, "Accept": "application/json"},
        )
        self.requests = 0
        self.bytes = 0
        self._last = 0.0
        self._robots: dict[str, RobotFileParser | None] = {}

    async def __aenter__(self) -> PoliteClient:
        return self

    async def __aexit__(self, *exc) -> None:
        await self.client.aclose()

    async def _space(self) -> None:
        wait = self._last + self.delay - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        self._last = time.monotonic()

    async def check_robots(self, url: str) -> None:
        """RFC 9309: 4xx on robots.txt means no restrictions; 5xx or failure means stay away."""
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            await self._space()
            self.requests += 1
            try:
                resp = await self.client.get(
                    f"{origin}/robots.txt", headers={"Accept": "text/plain"}
                )
            except httpx.HTTPError as exc:
                raise SourceBlocked(
                    "robots_unreachable", "robots.txt could not be fetched"
                ) from exc
            self.bytes += len(resp.content)
            if resp.status_code >= 500:
                raise SourceBlocked("robots_unavailable", "robots.txt returned a server error")
            if 400 <= resp.status_code < 500:
                self._robots[origin] = None
            else:
                parser = RobotFileParser()
                parser.parse(resp.text.splitlines())
                self._robots[origin] = parser
        parser = self._robots[origin]
        if parser is not None and not parser.can_fetch(self.user_agent, url):
            raise SourceBlocked("robots_disallowed", "robots.txt disallows this path for our bot")

    async def get_json(self, url: str, params: dict | None = None) -> object:
        if not url.startswith("https://"):
            raise FetchError("insecure_url", "only https sources are allowed")
        await self.check_robots(url)
        for attempt in range(3):
            await self._space()
            self.requests += 1
            try:
                resp = await self.client.get(url, params=params)
            except httpx.TimeoutException as exc:
                if attempt == 2:
                    raise FetchError("timeout", "the source did not respond in time") from exc
                await asyncio.sleep(2**attempt)
                continue
            except httpx.HTTPError as exc:
                raise FetchError("network_error", "could not reach the source") from exc
            self.bytes += len(resp.content)
            if resp.status_code in (401, 403):
                raise SourceBlocked("access_denied", f"the source answered {resp.status_code}")
            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt == 2:
                    raise FetchError(
                        "rate_limited" if resp.status_code == 429 else "source_error",
                        f"the source answered {resp.status_code}",
                    )
                retry_after = resp.headers.get("retry-after", "")
                wait = int(retry_after) if retry_after.isdigit() else 2 ** (attempt + 1)
                if wait > 60:
                    raise FetchError("rate_limited", "the source asked us to wait too long")
                await asyncio.sleep(wait)
                continue
            if resp.status_code != 200:
                raise FetchError("unexpected_status", f"the source answered {resp.status_code}")
            if len(resp.content) > MAX_RESPONSE_BYTES:
                raise FetchError("too_large", "the response was larger than allowed")
            try:
                return resp.json()
            except ValueError as exc:
                raise FetchError("invalid_json", "the response was not valid JSON") from exc
        raise FetchError("source_error", "the source kept failing")
