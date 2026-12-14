from app.core.config import normalize_async_database_url


def test_neon_pooled_url_is_normalised():
    url, args = normalize_async_database_url(
        "postgresql://u:p@ep-cool-1-pooler.eu-central-1.aws.neon.tech/nuvra?sslmode=require&channel_binding=require"
    )
    assert url.startswith("postgresql+asyncpg://")
    assert "sslmode" not in url and "channel_binding" not in url
    assert args["ssl"] == "require" and args["statement_cache_size"] == 0


def test_local_url_has_no_ssl():
    url, args = normalize_async_database_url("postgres://nuvra:nuvra@localhost:5432/nuvra")
    assert url == "postgresql+asyncpg://nuvra:nuvra@localhost:5432/nuvra" and args == {}
