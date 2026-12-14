async def test_liveness(client):
    r = await client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert "X-Request-ID" in r.headers


async def test_readiness_reports_components(client):
    r = await client.get("/api/v1/health/ready")
    body = r.json()
    assert body["components"]["database"]["status"] == "ok"
    assert body["components"]["pgvector"]["status"] == "ok"
    # No API keys in tests → AI reported as not configured, platform still healthy.
    assert body["components"]["ai"]["status"] == "not_configured"


async def test_unknown_route_uses_error_envelope(client):
    r = await client.get("/api/v1/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"
