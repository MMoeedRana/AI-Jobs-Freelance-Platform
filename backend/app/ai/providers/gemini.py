"""Google Gemini adapter (primary provider) via the official ``google-genai`` SDK."""

from __future__ import annotations

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.ai.errors import ProviderError, ProviderNotConfigured
from app.ai.providers.base import LLMProvider
from app.ai.types import GenerateRequest, Usage


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(self, api_key: str | None, model: str, embedding_model: str | None) -> None:
        self._api_key = api_key
        self.model = model
        self.embedding_model = embedding_model
        self._client: genai.Client | None = None

    def is_configured(self) -> bool:
        return bool(self._api_key)

    def _get_client(self) -> genai.Client:
        if not self._api_key:
            raise ProviderNotConfigured(self.name)
        if self._client is None:
            self._client = genai.Client(api_key=self._api_key)
        return self._client

    async def generate(self, request: GenerateRequest) -> tuple[str, Usage]:
        client = self._get_client()
        contents = [
            types.Content(
                role="model" if m.role == "assistant" else "user",
                parts=[types.Part.from_text(text=m.content)],
            )
            for m in request.messages
        ]
        config = types.GenerateContentConfig(
            system_instruction=request.system,
            temperature=request.temperature,
            max_output_tokens=request.max_output_tokens,
        )
        if request.json_schema:
            config.response_mime_type = "application/json"
            config.response_json_schema = request.json_schema
        try:
            resp = await client.aio.models.generate_content(
                model=self.model, contents=contents, config=config
            )
        except genai_errors.ClientError as exc:  # 4xx: bad key / quota / invalid request
            raise ProviderError(self.name, _short(exc), retryable=exc.code == 429) from exc
        except genai_errors.APIError as exc:  # 5xx
            raise ProviderError(self.name, _short(exc)) from exc
        text = resp.text or ""
        if not text.strip():
            raise ProviderError(self.name, "empty response")
        meta = resp.usage_metadata
        return text, Usage(
            input_tokens=getattr(meta, "prompt_token_count", None),
            output_tokens=getattr(meta, "candidates_token_count", None),
        )

    async def embed(self, texts: list[str], dimensions: int) -> list[list[float]]:
        client = self._get_client()
        try:
            resp = await client.aio.models.embed_content(
                model=self.embedding_model or "gemini-embedding-001",
                contents=texts,
                config=types.EmbedContentConfig(output_dimensionality=dimensions),
            )
        except genai_errors.APIError as exc:
            raise ProviderError(self.name, _short(exc)) from exc
        return [list(e.values or []) for e in (resp.embeddings or [])]


def _short(exc: Exception) -> str:
    return str(exc)[:300]
