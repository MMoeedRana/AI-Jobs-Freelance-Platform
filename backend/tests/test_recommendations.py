"""Staff data/ML admin and candidate recommendations, end to end through the API."""

from __future__ import annotations

from sqlalchemy import update

from app.db.session import get_sessionmaker
from app.models import ModelStatus, ModelVersion, PlatformRole, User
from tests.test_marketplace import _employer, _published_job


async def _set_role(user_id: str, role: PlatformRole) -> None:
    async with get_sessionmaker()() as db:
        await db.execute(update(User).where(User.id == user_id).values(platform_role=role))
        await db.commit()


async def _candidate(make_user):
    c, user = await make_user(name="Sana Candidate")
    r = await c.put(
        "/api/v1/me/profile",
        json={
            "headline": "Frontend developer building React and TypeScript interfaces",
            "summary": "I build accessible product UI with React, TypeScript and Next.js.",
            "location": "Lahore, Pakistan",
            "workplace_preferences": ["remote"],
            "years_experience": 3,
            "skills": [
                {"name": "React", "level": 5},
                {"name": "TypeScript", "level": 4},
                {"name": "JavaScript", "level": 4},
                {"name": "HTML & CSS", "level": 4},
            ],
        },
    )
    assert r.status_code == 200, r.text
    return c, user


async def test_staff_areas_are_hidden_and_admin_only(make_user):
    c, user = await make_user(name="Curious User")
    assert (await c.get("/api/v1/admin/ingestion/sources")).status_code == 404
    assert (await c.get("/api/v1/admin/ml/models")).status_code == 404
    assert (await c.get("/api/v1/admin/insights")).status_code == 404

    await _set_role(user["id"], PlatformRole.MODERATOR)
    sources = (await c.get("/api/v1/admin/ingestion/sources")).json()
    assert {s["key"] for s in sources} >= {"remotive", "arbeitnow", "demo-partner"}
    demo = next(s for s in sources if s["key"] == "demo-partner")
    r = await c.post(
        f"/api/v1/admin/ingestion/sources/{demo['id']}/approve", json={"terms_reviewed": True}
    )
    assert r.status_code == 403  # moderators can look, only admins can approve
    assert (await c.post("/api/v1/admin/ml/models/train", json={})).status_code == 403


async def test_demo_feed_ingestion_and_external_listings(make_user):
    admin, user = await make_user(name="Ada Admin")
    await _set_role(user["id"], PlatformRole.ADMIN)
    sources = (await admin.get("/api/v1/admin/ingestion/sources")).json()
    demo = next(s for s in sources if s["key"] == "demo-partner")

    r = await admin.post(f"/api/v1/admin/ingestion/sources/{demo['id']}/run")
    assert r.status_code == 409 and r.json()["error"]["code"] == "source_not_approved"
    r = await admin.post(
        f"/api/v1/admin/ingestion/sources/{demo['id']}/approve", json={"terms_reviewed": False}
    )
    assert r.status_code == 422
    r = await admin.post(
        f"/api/v1/admin/ingestion/sources/{demo['id']}/approve",
        json={"terms_reviewed": True, "note": "Built-in sample feed"},
    )
    assert r.json()["status"] == "approved"

    r = await admin.post(f"/api/v1/admin/ingestion/sources/{demo['id']}/run")
    assert r.status_code == 202, r.text
    run_id = r.json()["id"]
    run = (await admin.get(f"/api/v1/admin/ingestion/runs/{run_id}")).json()
    assert run["status"] == "succeeded", run
    assert run["counts"]["fetched"] == 40 and run["counts"]["created"] == 40
    assert run["counts"]["requests"] == 0  # the demo feed never touches the network
    assert run["events"][0]["kind"] == "started"
    again = await admin.post(f"/api/v1/admin/ingestion/sources/{demo['id']}/run")
    assert again.status_code == 409 and again.json()["error"]["code"] == "too_soon"

    page = (await admin.get("/api/v1/external-jobs", params={"source": "demo-partner"})).json()
    assert page["total"] == 40
    first = page["items"][0]
    assert first["is_demo"] and first["source"]["attribution"].startswith("Demo partner")
    assert first["description"] is None and first["skills"]
    detail = (await admin.get(f"/api/v1/external-jobs/{first['id']}")).json()
    assert "Sample listing" in detail["description"] and "<" not in detail["description"]
    searched = (await admin.get("/api/v1/external-jobs", params={"q": "Flutter"})).json()
    assert searched["total"] >= 1

    insights = (await admin.get("/api/v1/admin/insights")).json()
    assert insights["listings"]["external"] >= 40 and insights["listings"]["demo"] >= 40
    assert insights["top_skills"] and insights["pay_usd_month"]


async def test_recommendations_fallback_then_model(make_user):
    emp, _, org = await _employer(make_user, org="Fit Labs")
    good = await _published_job(
        emp, org, title="React Frontend Engineer", skills=["React", "TypeScript"]
    )
    far = await _published_job(
        emp, org, title="Accountant", skills=["Accounting", "Excel"], nice_to_have=[]
    )
    cand, _ = await _candidate(make_user)

    # Empty profile → no suggestions, clear reason.
    empty, _ = await make_user(name="Empty Profile")
    r = (await empty.get("/api/v1/me/recommendations")).json()
    assert r["items"] == [] and r["profile_ready"] is False

    # No active model yet → transparent rules, labelled as such.
    async with get_sessionmaker()() as db:
        await db.execute(
            update(ModelVersion)
            .where(ModelVersion.status == ModelStatus.ACTIVE)
            .values(status=ModelStatus.RETIRED)
        )
        await db.commit()
    r = (await cand.get("/api/v1/me/recommendations", params={"limit": 20})).json()
    assert r["model"]["fallback"] is True and r["model"]["version"] is None
    ids = [i["job"]["id"] for i in r["items"] if i["kind"] == "job"]
    assert good["id"] in ids and far["id"] not in ids  # no shared required skill → never shown
    top = next(i for i in r["items"] if i["kind"] == "job" and i["job"]["id"] == good["id"])
    assert sorted(top["fit"]["matched"]) == ["React", "TypeScript"] and top["fit"]["missing"] == []

    # Train (inline in tests) and activate a model through the admin API.
    admin, admin_user = await make_user(name="Ml Admin")
    await _set_role(admin_user["id"], PlatformRole.ADMIN)
    r = await admin.post("/api/v1/admin/ml/models/train", json={"source": "synthetic"})
    assert r.status_code == 202, r.text
    model_id = r.json()["id"]
    detail = (await admin.get(f"/api/v1/admin/ml/models/{model_id}")).json()
    assert detail["status"] == "candidate", detail.get("error")
    assert detail["dataset_kind"] == "synthetic" and "Synthetic demo data" in detail["model_card"]
    assert detail["metrics"]["test"]["roc_auc"] > 0.8 and detail["artifact_sha256"]
    assert (await admin.get("/api/v1/admin/ml/models")).json()[0]["headline"]["roc_auc"]
    r = await admin.post(f"/api/v1/admin/ml/models/{model_id}/activate")
    assert r.status_code == 200 and r.json()["status"] == "active"
    r = await admin.post(f"/api/v1/admin/ml/models/{model_id}/activate")
    assert r.status_code == 409  # already active

    r = (await cand.get("/api/v1/me/recommendations", params={"limit": 20})).json()
    assert r["model"]["fallback"] is False and r["model"]["dataset_kind"] == "synthetic"
    assert "synthetic" in r["model"]["notice"]
    top = next(i for i in r["items"] if i["kind"] == "job" and i["job"]["id"] == good["id"])
    fit = top["fit"]
    assert fit["band"] in {"strong", "good"} and 0 <= fit["score"] <= 1
    assert fit["reasons"] and all(x["impact"] in {"up", "down"} for x in fit["reasons"])

    single = (await cand.get(f"/api/v1/jobs/{good['id']}/fit")).json()
    assert single["fit"]["model"]["version"] == r["model"]["version"]
    no_skills = (await empty.get(f"/api/v1/jobs/{good['id']}/fit")).json()
    assert no_skills["fit"] is None and "skills" in no_skills["reason"]

    # Dismissed suggestions disappear; feedback on unknown items is 404.
    r = await cand.post(
        "/api/v1/recommendations/feedback",
        json={"kind": "job", "item_id": good["id"], "action": "dismiss"},
    )
    assert r.status_code == 204
    r = (await cand.get("/api/v1/me/recommendations", params={"limit": 20})).json()
    assert good["id"] not in [i["job"]["id"] for i in r["items"] if i["kind"] == "job"]
    r = await cand.post(
        "/api/v1/recommendations/feedback",
        json={"kind": "job", "item_id": org, "action": "open"},
    )
    assert r.status_code == 404

    # Platform-feedback training refuses honestly until there is enough real signal.
    r = await admin.post("/api/v1/admin/ml/models/train", json={"source": "platform"})
    failed = (await admin.get(f"/api/v1/admin/ml/models/{r.json()['id']}")).json()
    assert failed["status"] == "failed" and "Not enough real feedback" in failed["error"]
