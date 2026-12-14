"""Anthropic Claude adapter (fallback) via the official ``anthropic`` SDK.

Claude has no first-party embeddings endpoint, so this adapter is generation-only;
the embedding chain skips it automatically.
"""

from __future__ import annotations

import anthropic

from app.ai.errors import ProviderError, ProviderNotConfigured
from app.ai.providers.base import LLMProvider
from app.ai.types import GenerateRequest, Usage


class AnthropicProvider(LLMProvider):
    name = "anthropic"
    embedding_model = None

    def __init__(self, api_key: str | None, model: str) -> None:
        self._api_key = api_key
        self.model = model
        self._client: anthropic.AsyncAnthropic | None = None

    def is_configured(self) -> bool:
        return bool(self._api_key)

    def _get_client(self) -> anthropic.AsyncAnthropic:
        if not self._api_key:
            raise ProviderNotConfigured(self.name)
        if self._client is None:
            self._client = anthropic.AsyncAnthropic(api_key=self._api_key, max_retries=0)
        return self._client

    async def generate(self, request: GenerateRequest) -> tuple[str, Usage]:
        client = self._get_client()
        kwargs: dict = {
            "model": self.model,
            "max_tokens": request.max_output_tokens,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
        }
        if request.system:
            kwargs["system"] = request.system
        if request.json_schema:
            kwargs["output_config"] = {
                "format": {"type": "json_schema", "schema": request.json_schema}
            }
        try:
            resp = await client.messages.create(**kwargs)
        except anthropic.RateLimitError as exc:
            raise ProviderError(self.name, "rate limited", retryable=True) from exc
        except (
            anthropic.AuthenticationError,
            anthropic.PermissionDeniedError,
            anthropic.BadRequestError,
        ) as exc:
            raise ProviderError(self.name, str(exc)[:300], retryable=False) from exc
        except anthropic.AnthropicError as exc:
            raise ProviderError(self.name, str(exc)[:300]) from exc
        text = "".join(block.text for block in resp.content if block.type == "text")
        if not text.strip():
            raise ProviderError(self.name, "empty response")
        return text, Usage(
            input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens
        )
