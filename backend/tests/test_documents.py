"""Resume centre: upload → safety scan → extraction/OCR → parsing → review → apply, end to end.

The tests use real files built in memory (see ``docfiles.py``): a text PDF, an image-only "scanned"
PDF, DOCX, PNG, and deliberately unsafe variants.
"""

from __future__ import annotations

import pytest

from app.documents.parser import SkillMatcher, SkillTerm, parse_resume
from app.documents.scan import EICAR
from tests import docfiles
from tests.test_marketplace import _employer, _published_job

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
needs_ocr = pytest.mark.skipif(not docfiles.ocr_available(), reason="tesseract or font missing")


async def upload(c, data: bytes, name="cv.pdf", consent=True, label=None, ctype=PDF):
    form = {"processing_consent": "true" if consent else "false"}
    if label:
        form["label"] = label
    return await c.post("/api/v1/documents", files={"file": (name, data, ctype)}, data=form)


async def ready_doc(c, data: bytes, **kw) -> dict:
    r = await upload(c, data, **kw)
    assert r.status_code == 201, r.text
    detail = (await c.get(f"/api/v1/documents/{r.json()['id']}")).json()
    assert detail["status"] == "ready", detail
    return detail


def of(detail: dict, kind: str) -> list[dict]:
    return [e for e in detail["entities"] if e["entity_type"] == kind]


async def test_text_pdf_review_and_apply(make_user):
    c, user = await make_user(name="Amina K")

    r = await upload(c, docfiles.text_pdf(), consent=False)
    assert r.status_code == 422 and r.json()["error"]["code"] == "consent_required"

    detail = await ready_doc(c, docfiles.text_pdf(), name="../../etc/Amina CV.pdf")
    assert detail["filename"] == "Amina CV.pdf"  # path stripped, display only
    assert detail["is_primary"] and detail["scan_status"] == "clean"
    assert detail["pages"][0]["method"] == "text" and detail["page_count"] == 1
    assert {s["kind"] for s in detail["sections"]} >= {"experience", "education", "skills"}
    assert of(detail, "name")[0]["value"] == {"name": "Amina Khan"}
    assert of(detail, "email")[0]["value"]["email"] == "amina.khan@example.com"
    jobs = of(detail, "experience")
    assert [(e["value"]["title"], e["value"]["company"]) for e in jobs] == [
        ("Senior Frontend Engineer", "Nimbus Labs"),
        ("Frontend Developer", "Brightside Studio"),
    ]
    assert jobs[0]["value"]["current"] and jobs[1]["value"]["end"] == "2020-12"
    edu = of(detail, "education")[0]["value"]
    assert edu["institution"] == "University of the Punjab" and edu["field"] == "Computer Science"
    names = {e["value"]["name"] for e in of(detail, "skill")}
    assert {"React", "TypeScript", "GraphQL"} <= names
    assert all(0 < e["confidence"] <= 1 and e["evidence"] for e in detail["entities"])
    assert detail["runs"][0]["status"] == "succeeded"
    assert detail["runs"][0]["metrics"]["entities"]["experience"] == 2

    doc_id = detail["id"]
    base = f"/api/v1/documents/{doc_id}"

    # Nothing reaches the profile until the user accepts it.
    r = await c.post(f"{base}/apply")
    assert r.status_code == 422 and r.json()["error"]["code"] == "nothing_accepted"

    # Corrections are validated per type.
    exp_id = jobs[1]["id"]
    bad = {**jobs[1]["value"], "start": "2021-01", "end": "2019-01"}
    r = await c.patch(f"{base}/entities/{exp_id}", json={"status": "accepted", "value": bad})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_value"

    headline = of(detail, "headline")[0]
    r = await c.patch(
        f"{base}/entities/{headline['id']}",
        json={"status": "accepted", "value": {"headline": "Frontend Lead"}},
    )
    assert r.status_code == 200 and r.json()["status"] == "edited"

    r = await c.post(f"{base}/entities/review", json={"status": "accepted", "min_confidence": 0.6})
    assert r.status_code == 200
    counts = r.json()["counts"]
    assert counts["accepted"] >= 10 and counts["pending"] >= 0

    r = await c.post(f"{base}/apply")
    assert r.status_code == 200, r.text
    applied = r.json()["applied"]
    assert applied["experience"] == 2 and applied["education"] == 1 and applied["skill"] >= 5
    assert {s["type"] for s in r.json()["skipped"]} >= {"email", "phone"}  # stay on the CV

    profile = (await c.get("/api/v1/me/profile")).json()
    assert profile["headline"] == "Frontend Lead"
    assert profile["location"] == "Lahore, Pakistan"
    assert profile["links"]["linkedin"] == "https://linkedin.com/in/aminakhan"
    assert profile["years_experience"] == int(of(detail, "years_experience")[0]["value"]["years"])
    assert {"React", "TypeScript"} <= {s["name"] for s in profile["skills"]}
    assert {e["company"] for e in profile["experiences"]} == {"Nimbus Labs", "Brightside Studio"}
    assert [e["institution"] for e in profile["educations"]] == ["University of the Punjab"]

    # Applying twice never duplicates: profile details are marked applied, so nothing is re-sent.
    r = await c.post(f"{base}/apply")
    assert r.status_code == 200 and r.json()["applied"] == {}
    assert len((await c.get("/api/v1/me/profile")).json()["experiences"]) == 2

    # Owner download returns the exact bytes; others can't even see it exists.
    r = await c.get(f"{base}/file")
    assert r.status_code == 200 and r.content == docfiles.text_pdf()
    assert r.headers["x-content-type-options"] == "nosniff"
    other, _ = await make_user()
    for path in ("", "/file"):
        assert (await other.get(f"{base}{path}")).status_code == 404
    assert (await other.delete(base)).status_code == 404


@needs_ocr
async def test_scanned_pdf_goes_through_ocr(make_user):
    c, _ = await make_user()
    detail = await ready_doc(c, docfiles.scanned_pdf(rotate=2.0), name="scan.pdf")
    page = detail["pages"][0]
    assert page["method"] == "ocr"
    assert page["ocr_confidence"] > 0.8
    assert "deskewed" in page["flags"] and abs(page["quality"]["skew_degrees"]) > 1
    assert of(detail, "email")[0]["value"]["email"] == "amina.khan@example.com"
    assert len(of(detail, "experience")) == 2
    assert detail["runs"][0]["metrics"]["ocr_pages"] == 1


@needs_ocr
async def test_image_upload(make_user):
    c, _ = await make_user()
    detail = await ready_doc(c, docfiles.png(), name="cv.png", ctype="image/png")
    assert detail["content_type"] == "image/png" and detail["pages"][0]["method"] == "ocr"
    assert "React" in {e["value"]["name"] for e in of(detail, "skill")}


async def test_docx_and_unsafe_files(make_user):
    c, _ = await make_user()
    detail = await ready_doc(c, docfiles.docx_file(), name="cv.docx", ctype=DOCX)
    assert detail["content_type"] == DOCX and detail["pages"][0]["method"] == "docx"
    assert len(of(detail, "experience")) == 2

    # The type comes from the bytes: a renamed executable or text file is refused outright.
    r = await upload(c, b"MZ\x90\x00 not a cv", name="cv.pdf")
    assert r.status_code == 415 and r.json()["error"]["code"] == "unsupported_file_type"

    # Active content is quarantined before any parsing and can never be downloaded.
    unsafe = {
        "macro": (docfiles.docx_file(macro=True), "cv.docx", DOCX, "docx_macros"),
        "js": (
            docfiles.text_pdf(extra_catalog="/OpenAction << /S /JavaScript /JS (app.alert(1)) >> "),
            "cv.pdf",
            PDF,
            "pdf_active_content:javascript",
        ),
        "eicar": (docfiles.text_pdf() + b"\n%" + EICAR + b"\n", "cv.pdf", PDF, "eicar"),
    }
    for data, name, ctype, finding in unsafe.values():
        r = await upload(c, data, name=name, ctype=ctype)
        assert r.status_code == 201
        doc = (await c.get(f"/api/v1/documents/{r.json()['id']}")).json()
        assert doc["status"] == "quarantined" and doc["scan_status"] == "infected"
        assert any(f.startswith(finding) for f in doc["scan_findings"]), doc["scan_findings"]
        assert doc["entities"] == [] and doc["sections"] == []
        r = await c.get(f"/api/v1/documents/{doc['id']}/file")
        assert r.status_code == 409 and r.json()["error"]["code"] == "quarantined"
        assert (await c.post(f"/api/v1/documents/{doc['id']}/reprocess")).status_code == 409

    notes = (await c.get("/api/v1/notifications")).json()
    assert any(n["kind"] == "document.failed" for n in notes)


async def test_primary_version_and_delete(make_user):
    c, _ = await make_user()
    first = await ready_doc(c, docfiles.text_pdf(), label="General")
    second = await ready_doc(c, docfiles.docx_file(), name="b.docx", ctype=DOCX, label="Frontend")
    assert first["is_primary"] and not second["is_primary"]

    r = await c.patch(f"/api/v1/documents/{second['id']}", json={"is_primary": True})
    assert r.json()["is_primary"]
    docs = (await c.get("/api/v1/documents")).json()
    assert [d["label"] for d in docs] == ["Frontend", "General"]  # primary first
    assert [d["is_primary"] for d in docs] == [True, False]

    assert (await c.delete(f"/api/v1/documents/{second['id']}")).status_code == 204
    docs = (await c.get("/api/v1/documents")).json()
    assert [(d["label"], d["is_primary"]) for d in docs] == [("General", True)]


async def test_application_carries_resume_version(make_user):
    emp, _, org_id = await _employer(make_user)
    job = await _published_job(emp, org_id)
    talent, _ = await make_user(name="Amina Khan")
    doc = await ready_doc(talent, docfiles.text_pdf(), label="Frontend roles")

    stranger, _ = await make_user()
    foreign = await ready_doc(stranger, docfiles.text_pdf())
    r = await talent.post(
        f"/api/v1/jobs/{job['id']}/applications",
        json={"share_profile_consent": True, "resume_document_id": foreign["id"]},
    )
    assert r.status_code == 404  # someone else's CV

    r = await talent.post(
        f"/api/v1/jobs/{job['id']}/applications",
        json={"share_profile_consent": True, "resume_document_id": doc["id"]},
    )
    assert r.status_code == 201, r.text
    app = r.json()
    assert app["resume"] == {"id": doc["id"], "label": "Frontend roles"}

    pipeline = (await emp.get(f"/api/v1/jobs/{job['id']}/applications")).json()
    assert pipeline[0]["resume"]["label"] == "Frontend roles"
    r = await emp.get(f"/api/v1/applications/{app['id']}/resume")
    assert r.status_code == 200 and r.content == docfiles.text_pdf()

    other_emp, _, _ = await _employer(make_user, org="Other Co")
    assert (await other_emp.get(f"/api/v1/applications/{app['id']}/resume")).status_code == 404

    # Deleting the file wins over retention; the application still records what was sent.
    assert (await talent.delete(f"/api/v1/documents/{doc['id']}")).status_code == 204
    pipeline = (await emp.get(f"/api/v1/jobs/{job['id']}/applications")).json()
    assert pipeline[0]["resume"] == {"id": None, "label": "Frontend roles"}
    assert (await emp.get(f"/api/v1/applications/{app['id']}/resume")).status_code == 404


# ── Parser units ───────────────────────────────────────────────────────────────


def _matcher() -> SkillMatcher:
    return SkillMatcher(
        [
            SkillTerm("go", "Go", ("go", "golang")),
            SkillTerm("c++", "C++", ("c++", "cpp")),
            SkillTerm("node", "Node.js", ("node.js", "nodejs")),
            SkillTerm("cicd", "CI/CD", ("ci/cd",)),
        ]
    )


def test_parser_skill_boundaries_and_ambiguous_words():
    text = (
        "EXPERIENCE\nEngineer at Foo\n2019 - 2020\n- Helped the team go live with C++ and Node.js.\n"
        "- Set up CI/CD.\n\nSKILLS\nGo, C++"
    )
    parsed = parse_resume([(1, text)], _matcher())
    skills = {e.value["name"]: e for e in parsed.of("skill")}
    assert set(skills) == {"Go", "C++", "Node.js", "CI/CD"}
    assert skills["Go"].confidence >= 0.9  # only counted from the skills section…
    assert skills["Go"].value["mentions"] == 1  # …not from "go live" in prose


def test_years_are_merged_and_never_rounded_up():
    text = "EXPERIENCE\nDeveloper at A\nJan 2018 - Dec 2019\nDeveloper at B\nJun 2019 - May 2020\n"
    parsed = parse_resume([(1, text)], _matcher())
    years = parsed.of("years_experience")[0].value
    # Jan 2018 → May 2020 with the overlap counted once = 29 months → 2.0 years (not 2.5).
    assert years == {"years": 2.0, "basis": "dates"}
