"""OpenAI adapter (fallback) via the official ``openai`` SDK."""

from __future__ import annotations

import json

import openai

from app.ai.errors import ProviderError, ProviderNotConfigured
from app.ai.providers.base import LLMProvider
from app.ai.types import GenerateRequest, Usage


class OpenAIProvider(LLMProvider):
    name = "openai"

    def __init__(self, api_key: str | None, model: str, embedding_model: str | None) -> None:
        self._api_key = api_key
        self.model = model
        self.embedding_model = embedding_model
        self._client: openai.AsyncOpenAI | None = None

    def is_configured(self) -> bool:
        return bool(self._api_key)

    def _get_client(self) -> openai.AsyncOpenAI:
        if not self._api_key:
            raise ProviderNotConfigured(self.name)
        if self._client is None:
            # Retries are owned by our router so fallbacks stay fast and predictable.
            self._client = openai.AsyncOpenAI(api_key=self._api_key, max_retries=0)
        return self._client

    async def generate(self, request: GenerateRequest) -> tuple[str, Usage]:
        client = self._get_client()
        messages: list[dict] = []
        system = request.system or ""
        if request.json_schema:
            system += (
                "\n\nRespond ONLY with a JSON object that validates against this JSON schema:\n"
                + json.dumps(request.json_schema)
            )
        if system.strip():
            messages.append({"role": "system", "content": system.strip()})
        messages += [{"role": m.role, "content": m.content} for m in request.messages]
        kwargs: dict = {
            "model": self.model,
            "messages": messages,
            "max_completion_tokens": request.max_output_tokens,
            "temperature": request.temperature,
        }
        if request.json_schema:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            resp = await client.chat.completions.create(**kwargs)
        except openai.RateLimitError as exc:
            raise ProviderError(self.name, "rate limited", retryable=True) from exc
        except (
            openai.AuthenticationError,
            openai.PermissionDeniedError,
            openai.BadRequestError,
        ) as exc:
            raise ProviderError(self.name, str(exc)[:300], retryable=False) from exc
        except openai.OpenAIError as exc:
            raise ProviderError(self.name, str(exc)[:300]) from exc
        text = (resp.choices[0].message.content or "") if resp.choices else ""
        if not text.strip():
            raise ProviderError(self.name, "empty response")
        usage = resp.usage
        return text, Usage(
            input_tokens=getattr(usage, "prompt_tokens", None),
            output_tokens=getattr(usage, "completion_tokens", None),
        )

    async def embed(self, texts: list[str], dimensions: int) -> list[list[float]]:
        client = self._get_client()
        try:
            resp = await client.embeddings.create(
                model=self.embedding_model or "text-embedding-3-small",
                input=texts,
                dimensions=dimensions,
            )
        except openai.OpenAIError as exc:
            raise ProviderError(self.name, str(exc)[:300]) from exc
        return [d.embedding for d in resp.data]
