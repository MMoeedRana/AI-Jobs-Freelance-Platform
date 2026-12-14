from __future__ import annotations

import contextlib
import os

os.environ.setdefault("ENVIRONMENT", "test")
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://nuvra:nuvra@localhost:5432/nuvra_test"
)
os.environ["MIGRATION_DATABASE_URL"] = ""
os.environ["REDIS_URL"] = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")
for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "CLAMAV_HOST"):
    os.environ[key] = ""
# Documents: process in-process after the response, and store files in a throwaway folder.
import tempfile  # noqa: E402

os.environ["DOCUMENT_PROCESSING"] = "inline"
os.environ["TASK_DISPATCH"] = "inline"
os.environ["STORAGE_BACKEND"] = "local"
os.environ["STORAGE_DIR"] = tempfile.mkdtemp(prefix="nuvra-test-storage-")

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.redis import get_redis  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    import asyncio

    from app.scripts.seed import main as seed

    asyncio.run(seed(demo=False))  # skills taxonomy only; disposes its engine afterwards
    yield


@pytest.fixture(autouse=True)
async def clean_rate_limits():
    with contextlib.suppress(Exception):  # tests still run without Redis (limiter fails open)
        await get_redis().flushdb()
    yield


@pytest.fixture
async def client():
    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        await c.get("/api/v1/auth/csrf")
        c.headers["X-CSRF-Token"] = c.cookies.get("nv_csrf")
        yield c


@pytest.fixture
async def make_user():
    """Factory: registers a fresh account and returns an authenticated client + its user JSON."""
    import uuid

    from app.main import app

    clients: list[AsyncClient] = []

    async def _make(account_type: str = "talent", org: str | None = None, name: str = "Test User"):
        c = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        clients.append(c)
        await c.get("/api/v1/auth/csrf")
        c.headers["X-CSRF-Token"] = c.cookies.get("nv_csrf")
        payload = {
            "full_name": name,
            "email": f"u{uuid.uuid4().hex[:10]}@example.com",
            "password": "correct-horse-42",
            "account_type": account_type,
            "accept_terms": True,
        }
        if org:
            payload["organization_name"] = org
        r = await c.post("/api/v1/auth/register", json=payload)
        assert r.status_code == 201, r.text
        return c, r.json()

    yield _make
    for c in clients:
        await c.aclose()
