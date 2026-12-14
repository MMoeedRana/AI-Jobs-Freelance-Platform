"""End-to-end marketplace journeys without AI, plus tenant-isolation guarantees."""

from __future__ import annotations

from sqlalchemy import update

from app.db.session import get_sessionmaker
from app.models import PlatformRole, User

DESC = (
    "We are hiring a thoughtful engineer to build accessible product features end to end. "
    "You will collaborate with design, write tests that matter, review code kindly and help "
    "us ship reliable releases every week. Clear salary, clear process, remote friendly."
)


def job_payload(**kw):
    data = {
        "title": "Frontend Engineer",
        "description": DESC,
        "employment_type": "full_time",
        "workplace": "remote",
        "seniority": "mid",
        "salary_min": "40000",
        "salary_max": "60000",
        "currency": "USD",
        "pay_period": "year",
        "skills": ["React", "TypeScript"],
        "nice_to_have": ["Accessibility"],
    }
    data.update(kw)
    return data


async def _employer(make_user, org="Acme Labs"):
    c, user = await make_user("employer", org=org, name="Hira Recruiter")
    return c, user, user["organizations"][0]["id"]


async def _published_job(c, org_id, **kw):
    r = await c.post(f"/api/v1/orgs/{org_id}/jobs", json=job_payload(**kw))
    assert r.status_code == 201, r.text
    job = r.json()
    assert job["status"] == "draft" and job["can_manage"]
    r = await c.post(f"/api/v1/jobs/{job['id']}/publish")
    assert r.status_code == 200, r.text
    return r.json()


async def test_profile_roundtrip_and_skill_aliases(make_user):
    c, _ = await make_user()
    r = await c.put(
        "/api/v1/me/profile",
        json={
            "headline": "Frontend developer",
            "summary": "I build calm, accessible interfaces." * 3,
            "location": "Lahore",
            "workplace_preferences": ["remote"],
            "skills": [
                {"name": "reactjs", "level": 5},
                {"name": "TS", "level": 4},
                {"name": "React", "level": 2},
            ],
            "links": {"GitHub": "https://github.com/example"},
        },
    )
    assert r.status_code == 200, r.text
    prof = r.json()
    names = {s["name"]: s["level"] for s in prof["skills"]}
    assert names == {"React": 5, "TypeScript": 4}  # aliases resolved, duplicates collapsed
    assert prof["completeness"] > 0 and prof["exists"]

    r = await c.post(
        "/api/v1/me/experiences", json={"title": "Dev", "company": "X", "start_date": "2022-01-01"}
    )
    assert r.status_code == 201
    bad = await c.post(
        "/api/v1/me/experiences",
        json={"title": "Dev", "company": "X", "start_date": "2022-01-01", "end_date": "2021-01-01"},
    )
    assert bad.status_code == 422

    sk = await c.get("/api/v1/skills", params={"q": "post"})
    assert any(s["name"] == "PostgreSQL" for s in sk.json())


async def test_job_publish_quality_gate(make_user):
    c, _, org_id = await _employer(make_user)
    r = await c.post(f"/api/v1/orgs/{org_id}/jobs", json=job_payload(skills=[], nice_to_have=[]))
    job = r.json()
    r = await c.post(f"/api/v1/jobs/{job['id']}/publish")
    assert r.status_code == 400 and r.json()["error"]["code"] == "skills_required"

    scam = await _published_job(
        c,
        org_id,
        description=DESC + " Candidates must pay a registration fee and contact us on Telegram.",
    )
    assert scam["status"] == "pending_review"
    codes = {f["code"] for f in scam["quality_flags"]}
    assert {"payment_request", "off_platform_contact"} <= codes

    good = await _published_job(c, org_id)
    assert good["status"] == "published" and good["published_at"]

    # Editing a live job to add risky content sends it back to review.
    r = await c.patch(
        f"/api/v1/jobs/{good['id']}", json={"description": DESC + " Message us on WhatsApp."}
    )
    assert r.json()["status"] == "pending_review"


async def test_candidate_journey(make_user):
    emp, _, org_id = await _employer(make_user)
    job = await _published_job(emp, org_id, title="Quantum Widget Engineer")

    talent, tuser = await make_user(name="Ali Candidate")
    await talent.put("/api/v1/me/profile", json={"skills": [{"name": "React"}]})

    # Search (anonymous + personalised)
    r = await talent.get("/api/v1/jobs", params={"q": "quantum widget"})
    items = r.json()["items"]
    assert [i["id"] for i in items] == [job["id"]]
    assert items[0]["match"]["matched"] == ["React"] and items[0]["match"]["missing"] == [
        "TypeScript"
    ]
    assert items[0]["quality_flags"] is None  # org-only field hidden

    r = await talent.get("/api/v1/jobs", params={"skills": ["typescript"], "workplace": ["remote"]})
    assert job["id"] in [i["id"] for i in r.json()["items"]]

    assert (await talent.put(f"/api/v1/jobs/{job['id']}/save")).status_code == 204
    assert [j["id"] for j in (await talent.get("/api/v1/me/saved-jobs")).json()] == [job["id"]]

    # Consent is mandatory
    r = await talent.post(
        f"/api/v1/jobs/{job['id']}/applications", json={"share_profile_consent": False}
    )
    assert r.status_code == 422
    r = await talent.post(
        f"/api/v1/jobs/{job['id']}/applications",
        json={"cover_letter": "Hi!", "share_profile_consent": True},
    )
    assert r.status_code == 201, r.text
    app = r.json()
    assert app["stage"] == "applied" and app["conversation_id"]
    dup = await talent.post(
        f"/api/v1/jobs/{job['id']}/applications", json={"share_profile_consent": True}
    )
    assert dup.status_code == 409

    # Employer cannot apply to own job
    r = await emp.post(
        f"/api/v1/jobs/{job['id']}/applications", json={"share_profile_consent": True}
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "own_job"

    # Employer sees pipeline and the new-applicant notification
    notes = (await emp.get("/api/v1/notifications")).json()
    assert notes[0]["kind"] == "application.received"
    pipeline = (await emp.get(f"/api/v1/jobs/{job['id']}/applications")).json()
    assert pipeline[0]["applicant"]["full_name"] == "Ali Candidate"
    assert pipeline[0]["match"]["score"] == 50

    # Invalid jump, then valid moves with audit-friendly history
    r = await emp.post(f"/api/v1/applications/{app['id']}/stage", json={"stage": "applied"})
    assert r.status_code == 422
    r = await emp.post(
        f"/api/v1/applications/{app['id']}/stage",
        json={"stage": "shortlisted", "reason": "Strong portfolio"},
    )
    assert r.status_code == 200 and r.json()["stage"] == "shortlisted"
    r = await emp.post(
        f"/api/v1/applications/{app['id']}/notes", json={"body": "Great React depth"}
    )
    assert r.status_code == 201

    # Candidate sees timeline without internal reasons or notes
    detail = (await talent.get(f"/api/v1/applications/{app['id']}")).json()
    assert [e["to_stage"] for e in detail["events"]] == ["applied", "shortlisted"]
    assert all(e["reason"] is None for e in detail["events"]) and detail["notes"] is None
    unread = (await talent.get("/api/v1/notifications/unread-count")).json()
    assert unread["notifications"] >= 1

    # Messaging both ways + unread counts
    conv = app["conversation_id"]
    r = await emp.post(
        f"/api/v1/conversations/{conv}/messages", json={"body": "Can you chat Tuesday?"}
    )
    assert r.status_code == 201
    inbox = (await talent.get("/api/v1/conversations")).json()
    assert inbox[0]["unread"] == 1 and inbox[0]["counterpart"] == "Acme Labs"
    assert (await talent.post(f"/api/v1/conversations/{conv}/read")).status_code == 204
    assert (await talent.get("/api/v1/conversations")).json()[0]["unread"] == 0
    await talent.post(f"/api/v1/conversations/{conv}/messages", json={"body": "Yes, works for me."})
    msgs = (await emp.get(f"/api/v1/conversations/{conv}/messages")).json()
    assert [m["body"] for m in msgs] == ["Can you chat Tuesday?", "Yes, works for me."]

    # Withdraw, then cannot be moved by employer except reopen rules
    r = await talent.post(f"/api/v1/applications/{app['id']}/withdraw")
    assert r.json()["stage"] == "withdrawn"
    r = await emp.post(f"/api/v1/applications/{app['id']}/stage", json={"stage": "interview"})
    assert r.status_code == 400

    ov = (await talent.get("/api/v1/me/overview")).json()
    assert ov["applications"] == {"withdrawn": 1} and ov["saved_jobs"] == 1


async def test_tenant_isolation(make_user):
    emp_a, _, org_a = await _employer(make_user, "Org A")
    emp_b, _, org_b = await _employer(make_user, "Org B")
    draft = (await emp_a.post(f"/api/v1/orgs/{org_a}/jobs", json=job_payload())).json()
    live = await _published_job(emp_a, org_a)
    talent, _ = await make_user()
    app = (
        await talent.post(
            f"/api/v1/jobs/{live['id']}/applications", json={"share_profile_consent": True}
        )
    ).json()

    # Org B can't see A's drafts, workspace, pipeline, applications, notes or conversations.
    assert (await emp_b.get(f"/api/v1/jobs/{draft['id']}")).status_code == 404
    assert (await emp_b.get(f"/api/v1/orgs/{org_a}")).status_code == 404
    assert (await emp_b.get(f"/api/v1/orgs/{org_a}/jobs")).status_code == 404
    assert (
        await emp_b.patch(f"/api/v1/jobs/{live['id']}", json={"title": "Hijacked"})
    ).status_code == 404
    assert (await emp_b.get(f"/api/v1/jobs/{live['id']}/applications")).status_code == 404
    assert (await emp_b.get(f"/api/v1/applications/{app['id']}")).status_code == 404
    assert (
        await emp_b.post(f"/api/v1/applications/{app['id']}/stage", json={"stage": "rejected"})
    ).status_code == 404
    assert (
        await emp_b.get(f"/api/v1/conversations/{app['conversation_id']}/messages")
    ).status_code == 404
    assert (await emp_b.post(f"/api/v1/orgs/{org_a}/jobs", json=job_payload())).status_code == 404

    # Published job is public, but org-only fields are hidden from other tenants.
    pub = (await emp_b.get(f"/api/v1/jobs/{live['id']}")).json()
    assert pub["quality_flags"] is None and pub["applicant_count"] is None and not pub["can_manage"]

    # Another candidate can't read someone else's application.
    other, _ = await make_user()
    assert (await other.get(f"/api/v1/applications/{app['id']}")).status_code == 404

    # Anonymous visitors only see published listings.
    from httpx import ASGITransport, AsyncClient

    from app.main import app as asgi

    async with AsyncClient(transport=ASGITransport(app=asgi), base_url="http://test") as anon:
        assert (await anon.get(f"/api/v1/jobs/{draft['id']}")).status_code == 404
        assert (await anon.get(f"/api/v1/jobs/{live['id']}")).status_code == 200
        assert (await anon.get("/api/v1/me/applications")).status_code == 401
    assert org_b != org_a


async def test_workspace_roles(make_user):
    owner, _, org = await _employer(make_user)
    _, analyst_user = await make_user(name="Ana Lyst")
    r = await owner.post(
        f"/api/v1/orgs/{org}/members", json={"email": analyst_user["email"], "role": "analyst"}
    )
    assert r.status_code == 201
    member_id = r.json()["id"]
    # Reuse the analyst's own session by logging in again
    from httpx import ASGITransport, AsyncClient

    from app.main import app as asgi

    async with AsyncClient(transport=ASGITransport(app=asgi), base_url="http://test") as analyst:
        await analyst.get("/api/v1/auth/csrf")
        analyst.headers["X-CSRF-Token"] = analyst.cookies.get("nv_csrf")
        await analyst.post(
            "/api/v1/auth/login",
            json={"email": analyst_user["email"], "password": "correct-horse-42"},
        )
        assert (await analyst.get(f"/api/v1/orgs/{org}/jobs")).status_code == 200
        r = await analyst.post(f"/api/v1/orgs/{org}/jobs", json=job_payload())
        assert r.status_code == 403
        r = await analyst.post(f"/api/v1/orgs/{org}/members", json={"email": "x@example.com"})
        assert r.status_code == 403

    # Last owner can't be demoted
    members = (await owner.get(f"/api/v1/orgs/{org}/members")).json()
    owner_member = next(m for m in members if m["role"] == "owner")
    r = await owner.patch(
        f"/api/v1/orgs/{org}/members/{owner_member['id']}", json={"role": "admin"}
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "last_owner"
    assert (await owner.delete(f"/api/v1/orgs/{org}/members/{member_id}")).status_code == 204


async def test_freelance_journey(make_user):
    client, _, org = await _employer(make_user, "Client Co")
    r = await client.post(
        f"/api/v1/orgs/{org}/projects",
        json={
            "title": "Build a dashboard",
            "description": DESC,
            "budget_type": "fixed",
            "budget_min": "500",
            "budget_max": "900",
            "duration_weeks": 3,
            "skills": ["Power BI", "SQL"],
        },
    )
    assert r.status_code == 201, r.text
    project = r.json()
    project = (await client.post(f"/api/v1/projects/{project['id']}/publish")).json()
    assert project["status"] == "open"

    f1, _ = await make_user(name="Freelancer One")
    f2, _ = await make_user(name="Freelancer Two")
    found = (await f1.get("/api/v1/projects", params={"q": "dashboard"})).json()
    assert project["id"] in [p["id"] for p in found["items"]]

    body = {
        "cover_letter": "I have shipped many Power BI dashboards for retail clients. " * 2,
        "price": "750.00",
        "timeline_days": 14,
        "share_profile_consent": True,
    }
    p1 = (await f1.post(f"/api/v1/projects/{project['id']}/proposals", json=body)).json()
    p2 = (
        await f2.post(f"/api/v1/projects/{project['id']}/proposals", json={**body, "price": "640"})
    ).json()
    assert p1["status"] == "submitted" and p1["conversation_id"]
    assert (
        await f1.post(f"/api/v1/projects/{project['id']}/proposals", json=body)
    ).status_code == 409

    listed = (
        await client.get(f"/api/v1/projects/{project['id']}/proposals", params={"sort": "price"})
    ).json()
    assert [x["id"] for x in listed] == [p2["id"], p1["id"]]
    # Freelancers can't decide on proposals
    assert (
        await f1.post(f"/api/v1/proposals/{p2['id']}/decision", json={"status": "declined"})
    ).status_code == 404

    r = await client.post(f"/api/v1/proposals/{p1['id']}/decision", json={"status": "accepted"})
    assert r.status_code == 200 and r.json()["status"] == "accepted"
    mine2 = (await f2.get("/api/v1/me/proposals")).json()
    assert mine2[0]["status"] == "declined" and mine2[0]["status_reason"]
    detail = (await client.get(f"/api/v1/projects/{project['id']}")).json()
    assert detail["status"] == "in_progress"
    assert (
        await f2.post(f"/api/v1/projects/{project['id']}/proposals", json=body)
    ).status_code == 404


async def test_moderation_queue_and_reports(make_user):
    emp, _, org = await _employer(make_user)
    risky = await _published_job(
        emp, org, description=DESC + " Send us bitcoin to reserve your interview."
    )
    assert risky["status"] == "pending_review"

    staff, staff_user = await make_user(name="Mod Erator")
    assert (await staff.get("/api/v1/admin/review-queue")).status_code == 404  # not staff yet
    async with get_sessionmaker()() as db:
        await db.execute(
            update(User)
            .where(User.id == staff_user["id"])
            .values(platform_role=PlatformRole.MODERATOR)
        )
        await db.commit()
    queue = (await staff.get("/api/v1/admin/review-queue")).json()
    assert risky["id"] in [i["id"] for i in queue]
    r = await staff.post(
        f"/api/v1/admin/jobs/{risky['id']}/review",
        json={"decision": "reject", "note": "Payment request"},
    )
    assert r.json()["status"] == "rejected"
    job = (await emp.get(f"/api/v1/jobs/{risky['id']}")).json()
    assert job["status"] == "rejected" and job["moderation_note"] == "Payment request"

    live = await _published_job(emp, org)
    reporter, _ = await make_user()
    r = await reporter.post(
        "/api/v1/reports",
        json={"target_type": "job", "target_id": live["id"], "reason": "misleading"},
    )
    assert r.status_code == 201
    reports = (await staff.get("/api/v1/admin/reports")).json()
    rep = next(x for x in reports if x["target_id"] == live["id"])
    assert rep["target_label"] == "Frontend Engineer"
    r = await staff.post(
        f"/api/v1/admin/reports/{rep['id']}/resolve",
        json={"status": "actioned", "resolution": "Misleading salary", "unpublish": True},
    )
    assert r.json()["status"] == "actioned"
    assert (await reporter.get(f"/api/v1/jobs/{live['id']}")).status_code == 404


async def test_org_member_can_open_thread_from_pipeline(make_user):
    emp, _, org = await _employer(make_user)
    job = await _published_job(emp, org)
    talent, _ = await make_user(name="Sana Talent")
    app = (
        await talent.post(
            f"/api/v1/jobs/{job['id']}/applications", json={"share_profile_consent": True}
        )
    ).json()
    conv = await emp.get(f"/api/v1/conversations/{app['conversation_id']}")
    assert conv.status_code == 200 and conv.json()["counterpart"] == "Sana Talent"
    stranger, _ = await make_user()
    assert (
        await stranger.get(f"/api/v1/conversations/{app['conversation_id']}")
    ).status_code == 404
