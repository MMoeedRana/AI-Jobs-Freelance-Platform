import uuid

from httpx import ASGITransport, AsyncClient


def _payload(**overrides):
    data = {
        "full_name": "Ayesha Khan",
        "email": f"ayesha+{uuid.uuid4().hex[:8]}@example.com",
        "password": "correct-horse-42",
        "account_type": "talent",
        "accept_terms": True,
    }
    data.update(overrides)
    return data


async def test_register_login_me_logout(client):
    data = _payload()
    r = await client.post("/api/v1/auth/register", json=data)
    assert r.status_code == 201, r.text
    assert r.json()["email_verified"] is False
    assert client.cookies.get("nv_access")

    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200 and me.json()["email"] == data["email"]

    out = await client.post("/api/v1/auth/logout")
    assert out.status_code == 200
    client.cookies.delete("nv_access")
    assert (await client.get("/api/v1/auth/me")).status_code == 401

    r = await client.post(
        "/api/v1/auth/login", json={"email": data["email"].upper(), "password": data["password"]}
    )
    assert r.status_code == 200


async def test_employer_gets_owner_workspace(client):
    r = await client.post(
        "/api/v1/auth/register",
        json=_payload(account_type="employer", organization_name="Indus Robotics"),
    )
    assert r.status_code == 201
    orgs = r.json()["organizations"]
    assert orgs[0]["name"] == "Indus Robotics" and orgs[0]["role"] == "owner"


async def test_duplicate_email_conflict(client):
    data = _payload()
    assert (await client.post("/api/v1/auth/register", json=data)).status_code == 201
    r = await client.post("/api/v1/auth/register", json=data)
    assert r.status_code == 409 and r.json()["error"]["code"] == "email_taken"


async def test_weak_password_and_terms_rejected(client):
    r = await client.post("/api/v1/auth/register", json=_payload(password="short"))
    assert r.status_code == 422
    r = await client.post("/api/v1/auth/register", json=_payload(accept_terms=False))
    assert r.status_code == 422


async def test_wrong_password_is_generic(client):
    data = _payload()
    await client.post("/api/v1/auth/register", json=data)
    r = await client.post(
        "/api/v1/auth/login", json={"email": data["email"], "password": "nope-nope-1"}
    )
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_credentials"


async def test_csrf_required_for_unsafe_requests():
    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = await c.post("/api/v1/auth/login", json={"email": "a@b.co", "password": "x"})
        assert r.status_code == 403 and r.json()["error"]["code"] == "csrf_failed"


async def test_refresh_rotation_and_reuse_detection(client):
    await client.post("/api/v1/auth/register", json=_payload())
    old_refresh = client.cookies.get("nv_refresh")
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 200
    assert client.cookies.get("nv_refresh") != old_refresh

    # Replaying the rotated token revokes the whole session.
    client.cookies.set("nv_refresh", old_refresh, path="/api/v1/auth")
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 401
    client.cookies.clear()
    await client.get("/api/v1/auth/csrf")
    client.headers["X-CSRF-Token"] = client.cookies.get("nv_csrf")
    assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_password_reset_flow(client, monkeypatch):
    sent = {}

    class Capture:
        async def send(self, to, subject, body):
            sent["body"] = body

    monkeypatch.setattr("app.api.v1.auth.get_email_sender", lambda: Capture())
    data = _payload()
    await client.post("/api/v1/auth/register", json=data)
    r = await client.post("/api/v1/auth/forgot-password", json={"email": data["email"]})
    assert r.status_code == 200
    token = sent["body"].split("token=")[1].strip()

    r = await client.post(
        "/api/v1/auth/reset-password", json={"token": token, "password": "brand-new-pass-7"}
    )
    assert r.status_code == 200
    # Token is single use.
    r = await client.post(
        "/api/v1/auth/reset-password", json={"token": token, "password": "brand-new-pass-8"}
    )
    assert r.status_code == 400
    r = await client.post(
        "/api/v1/auth/login", json={"email": data["email"], "password": "brand-new-pass-7"}
    )
    assert r.status_code == 200


async def test_email_verification(client, monkeypatch):
    sent = {}

    class Capture:
        async def send(self, to, subject, body):
            sent["body"] = body

    monkeypatch.setattr("app.api.v1.auth.get_email_sender", lambda: Capture())
    await client.post("/api/v1/auth/register", json=_payload())
    token = sent["body"].split("token=")[1].strip()
    assert (
        await client.post("/api/v1/auth/verify-email", json={"token": token})
    ).status_code == 200
    assert (await client.get("/api/v1/auth/me")).json()["email_verified"] is True


async def test_sessions_list_and_revoke(client):
    await client.post("/api/v1/auth/register", json=_payload())
    sessions = (await client.get("/api/v1/auth/sessions")).json()
    assert len(sessions) == 1 and sessions[0]["current"] is True
    r = await client.delete(f"/api/v1/auth/sessions/{uuid.uuid4()}")
    assert r.status_code == 404
