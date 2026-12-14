from __future__ import annotations

from abc import ABC, abstractmethod

from app.ai.errors import CapabilityNotSupported
from app.ai.types import GenerateRequest, Usage


class LLMProvider(ABC):
    """Adapter contract. Each vendor SDK lives behind exactly one implementation."""

    name: str
    model: str
    embedding_model: str | None = None

    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    async def generate(self, request: GenerateRequest) -> tuple[str, Usage]: ...

    async def embed(self, texts: list[str], dimensions: int) -> list[list[float]]:
        raise CapabilityNotSupported(self.name, "embeddings")

    @property
    def supports_embeddings(self) -> bool:
        return self.embedding_model is not None
