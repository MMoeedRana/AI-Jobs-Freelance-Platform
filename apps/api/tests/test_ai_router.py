import pytest
from pydantic import BaseModel

from app.ai.errors import AllProvidersFailed, ProviderError
from app.ai.providers.base import LLMProvider
from app.ai.router import ModelRouter
from app.ai.types import ChatMessage, GenerateRequest, Usage


class Fake(LLMProvider):
    def __init__(self, name, replies=None, configured=True, embed_dim=None):
        self.name, self.model = name, f"{name}-model"
        self.embedding_model = f"{name}-embed" if embed_dim else None
        self._replies = list(replies or [])
        self._configured = configured
        self._dim = embed_dim
        self.calls = 0

    def is_configured(self):
        return self._configured

    async def generate(self, request):
        self.calls += 1
        reply = self._replies.pop(0) if self._replies else "ok"
        if isinstance(reply, Exception):
            raise reply
        return reply, Usage(input_tokens=3, output_tokens=5)

    async def embed(self, texts, dimensions):
        return [[0.1] * self._dim for _ in texts]


REQ = GenerateRequest(messages=[ChatMessage(role="user", content="hi")])


def make(*providers, **kw):
    return ModelRouter(
        providers={p.name: p for p in providers},
        order=[p.name for p in providers],
        embedding_order=[p.name for p in providers],
        embedding_dimensions=4,
        max_retries=0,
        **kw,
    )


async def test_primary_success_uses_gemini_first():
    g, o = Fake("gemini", ["hello"]), Fake("openai")
    result = await make(g, o).generate(REQ)
    assert result.provider == "gemini" and o.calls == 0


async def test_falls_back_when_primary_fails():
    g = Fake("gemini", [ProviderError("gemini", "quota", retryable=False)])
    o = Fake("openai", ["from openai"])
    result = await make(g, o).generate(REQ)
    assert result.provider == "openai"
    assert [a.status for a in result.attempts] == ["error", "ok"]


async def test_unconfigured_providers_are_skipped():
    g = Fake("gemini", configured=False)
    a = Fake("anthropic", ["claude says hi"])
    result = await make(g, a).generate(REQ)
    assert result.provider == "anthropic" and g.calls == 0
    assert result.attempts[0].status == "skipped"


async def test_all_fail_raises_with_attempts():
    g = Fake("gemini", [ProviderError("gemini", "down")])
    with pytest.raises(AllProvidersFailed) as info:
        await make(g).generate(REQ)
    assert info.value.attempts[0].provider == "gemini"


async def test_circuit_opens_after_threshold():
    g = Fake("gemini", [ProviderError("gemini", "x", retryable=False)] * 5)
    o = Fake("openai", ["a", "b", "c", "d"])
    router = make(g, o, failure_threshold=2, cooldown_seconds=999)
    for _ in range(3):
        await router.generate(REQ)
    assert g.calls == 2  # third call skipped gemini entirely


class Tip(BaseModel):
    headline: str


async def test_structured_output_falls_back_on_invalid_json():
    g = Fake("gemini", ["not json at all"])
    o = Fake("openai", ['```json\n{"headline": "Ship it"}\n```'])
    tip, result = await make(g, o).generate_structured(REQ, Tip)
    assert tip.headline == "Ship it" and result.provider == "openai"


async def test_embeddings_skip_generation_only_providers():
    a = Fake("anthropic")  # no embeddings
    g = Fake("gemini", embed_dim=4)
    result = await make(a, g).embed(["one", "two"])
    assert result.provider == "gemini" and len(result.vectors) == 2
