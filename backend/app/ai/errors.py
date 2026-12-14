from __future__ import annotations


class ProviderError(Exception):
    """A single provider failed. ``retryable`` hints whether a retry might succeed."""

    def __init__(self, provider: str, message: str, *, retryable: bool = True) -> None:
        super().__init__(f"{provider}: {message}")
        self.provider = provider
        self.retryable = retryable


class ProviderNotConfigured(ProviderError):
    def __init__(self, provider: str) -> None:
        super().__init__(provider, "not configured (missing API key)", retryable=False)


class CapabilityNotSupported(ProviderError):
    def __init__(self, provider: str, capability: str) -> None:
        super().__init__(provider, f"does not support {capability}", retryable=False)


class AllProvidersFailed(Exception):
    def __init__(self, attempts: list) -> None:
        super().__init__("All AI providers failed or are unavailable")
        self.attempts = attempts
