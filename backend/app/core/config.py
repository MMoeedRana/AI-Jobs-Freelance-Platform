"""Application settings loaded from environment variables (12-factor).

Every secret comes from the environment; nothing sensitive is hard-coded.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_DEFAULT_KEY = "dev-insecure-secret-key-change-me-please-0123456789"  # noqa: S105


def _csv(value: str) -> list[str]:
    return [item.strip().lower() for item in value.split(",") if item.strip()]


def normalize_async_database_url(raw: str) -> tuple[str, dict]:
    """Turn any Postgres URL (Neon console, Docker, Heroku-style) into an asyncpg URL.

    Returns ``(url, connect_args)``.

    * ``postgres://`` / ``postgresql://`` → ``postgresql+asyncpg://``
    * libpq-only params (``sslmode``, ``channel_binding``) are translated/stripped,
      because asyncpg rejects them.
    * Neon *pooled* endpoints (host contains ``-pooler``) run PgBouncer in transaction
      mode, which is incompatible with asyncpg's prepared-statement cache, so it is
      disabled there.
    """
    parts = urlsplit(raw)
    scheme = parts.scheme
    if scheme in {"postgres", "postgresql", "postgresql+psycopg", "postgresql+psycopg2"}:
        scheme = "postgresql+asyncpg"

    query = dict(parse_qsl(parts.query))
    connect_args: dict = {}
    sslmode = query.pop("sslmode", None)
    query.pop("channel_binding", None)
    if sslmode and sslmode != "disable":
        connect_args["ssl"] = "require" if sslmode in {"require", "prefer", "allow"} else sslmode
    if "ssl" in query:
        connect_args["ssl"] = query.pop("ssl")

    host = parts.hostname or ""
    if "-pooler" in host:
        connect_args["statement_cache_size"] = 0
        query["prepared_statement_cache_size"] = "0"

    url = urlunsplit((scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
    return url, connect_args


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ── App ────────────────────────────────────────────────────────────────
    app_name: str = "Nuvra API"
    environment: Literal["local", "test", "staging", "production"] = "local"
    api_prefix: str = "/api/v1"
    secret_key: SecretStr = SecretStr(_INSECURE_DEFAULT_KEY)
    web_origin: str = "http://localhost:3000"
    cors_origins_raw: str = Field(default="http://localhost:3000", alias="CORS_ORIGINS")

    # ── Auth ───────────────────────────────────────────────────────────────
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 30
    email_token_ttl_hours: int = 24
    password_reset_ttl_minutes: int = 30
    cookie_secure: bool = False
    cookie_domain: str | None = None

    # ── Data stores ────────────────────────────────────────────────────────
    database_url: str = "postgresql://nuvra:nuvra@localhost:5432/nuvra"
    migration_database_url: str | None = None
    db_pool_size: int = 5
    db_max_overflow: int = 5
    redis_url: str = "redis://localhost:6379/0"

    # ── AI providers ───────────────────────────────────────────────────────
    llm_provider_order_raw: str = Field(
        default="gemini,openai,anthropic", alias="LLM_PROVIDER_ORDER"
    )
    embedding_provider_order_raw: str = Field(
        default="gemini,openai", alias="EMBEDDING_PROVIDER_ORDER"
    )
    embedding_dimensions: int = 768
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 1
    llm_circuit_failure_threshold: int = 3
    llm_circuit_cooldown_seconds: float = 60.0

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"

    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-4.1-mini"
    openai_embedding_model: str = "text-embedding-3-small"

    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-sonnet-5-5"

    # ── Agents (Phase 4) ───────────────────────────────────────────────────
    ai_daily_token_budget: int = 200_000  # per user, input + output tokens
    ai_daily_run_limit: int = 60  # agent runs per user per day
    agent_max_steps: int = 12  # graph nodes per run
    agent_timeout_seconds: float = 90.0  # wall clock per run
    approval_ttl_minutes: int = 30  # a proposed write action expires after this

    # ── Rate limits (requests / window seconds) ────────────────────────────
    rate_limit_auth: tuple[int, int] = (10, 60)
    rate_limit_ai: tuple[int, int] = (20, 60)
    rate_limit_write: tuple[int, int] = (60, 60)  # applications, proposals, messages, reports
    rate_limit_upload: tuple[int, int] = (10, 3600)

    # Documents (Phase 3)
    storage_backend: Literal["local", "s3"] = "local"
    storage_dir: str = "var/storage"  # local backend; relative to the working directory
    s3_bucket: str | None = None
    s3_endpoint_url: str | None = (
        None  # e.g. Cloudflare R2: https://<account>.r2.cloudflarestorage.com
    )
    s3_region: str = "auto"
    s3_access_key_id: SecretStr | None = None
    s3_secret_access_key: SecretStr | None = None
    signed_url_ttl_seconds: int = 300
    upload_max_bytes: int = 10 * 1024 * 1024
    upload_max_pages: int = 15
    max_documents_per_user: int = 10
    # "celery" hands processing to the worker; "inline" runs it in the API process after the
    # response (tests, and local dev without a worker).
    document_processing: Literal["celery", "inline"] = "celery"
    ocr_languages: str = "eng"
    clamav_host: str | None = None  # clamd over TCP; when unset only structural checks run
    clamav_port: int = 3310

    # Background work for ingestion and model training: "celery" (worker) or "inline" (tests,
    # local dev without a worker — runs in the API process after the response).
    task_dispatch: Literal["celery", "inline"] = "celery"
    # Identifies the platform's fetcher to sources (no personal data). Set a contact URL in prod.
    ingestion_user_agent: str = "NuvraJobsBot/0.1"

    @model_validator(mode="after")
    def _guard_production(self) -> Settings:
        if self.environment in {"staging", "production"}:
            if self.secret_key.get_secret_value() == _INSECURE_DEFAULT_KEY:
                raise ValueError("SECRET_KEY must be set outside local development")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true outside local development")
        return self

    # ── Derived values ─────────────────────────────────────────────────────
    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins_raw.split(",") if o.strip()]

    @property
    def llm_provider_order(self) -> list[str]:
        return _csv(self.llm_provider_order_raw)

    @property
    def embedding_provider_order(self) -> list[str]:
        return _csv(self.embedding_provider_order_raw)

    @property
    def async_database(self) -> tuple[str, dict]:
        return normalize_async_database_url(self.database_url)

    @property
    def async_migration_database(self) -> tuple[str, dict]:
        return normalize_async_database_url(self.migration_database_url or self.database_url)

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
