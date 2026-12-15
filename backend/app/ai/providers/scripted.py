"""A deterministic provider for tests and offline evaluations. Never configured in production.

It answers with whatever the supplied function returns for a request (a dict is sent as JSON, an
exception is raised as a provider failure). Evaluations use it to replay adversarial model
outputs (invented citations, fabricated skills, tool requests) and check that the guardrails
catch them, without network access or API keys.
"""

from __future__ import annotations

import json
from collections.abc import Callable

from app.ai.errors import ProviderError
from app.ai.providers.base import LLMProvider
from app.ai.router import ModelRouter
from app.ai.types import GenerateRequest, Usage

Responder = Callable[[GenerateRequest], "str | dict | Exception"]


class ScriptedProvider(LLMProvider):
    name = "scripted"

    def __init__(self, respond: Responder, model: str = "scripted-1") -> None:
        self.respond = respond
        self.model = model
        self.embedding_model = None
        self.calls: list[GenerateRequest] = []

    def is_configured(self) -> bool:
        return True

    async def generate(self, request: GenerateRequest) -> tuple[str, Usage]:
        self.calls.append(request)
        out = self.respond(request)
        if isinstance(out, Exception):
            raise ProviderError(self.name, str(out) or "scripted failure", retryable=False)
        text = out if isinstance(out, str) else json.dumps(out)
        prompt_chars = len(request.system or "") + sum(len(m.content) for m in request.messages)
        return text, Usage(input_tokens=prompt_chars // 4, output_tokens=len(text) // 4)


def scripted_router(respond: Responder) -> tuple[ModelRouter, ScriptedProvider]:
    p = ScriptedProvider(respond)
    return (
        ModelRouter(providers={p.name: p}, order=[p.name], embedding_order=[], max_retries=0),
        p,
    )
