"""Resume centre: upload, processing status, review and correction, apply to profile, delete.

Only the owner can see a document. Anyone else gets 404. The one exception is a resume attached
to an application: the hiring team of that organisation can download that file through
``GET /applications/{id}/resume``.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Form, Response, UploadFile
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select, update

from app.api.deps import DB, Ctx, CurrentPrincipal
from app.core.config import get_settings
from app.core.errors import AppError, Conflict, NotFound
from app.core.redis import enforce_rate_limit
from app.db.session import get_sessionmaker
from app.documents.pipeline import FAILURE_MESSAGES, process_document
from app.documents.validation import UploadRejected, clean_filename, sniff
from app.models import (
    Application,
    Document,
    DocumentConsent,
    DocumentProcessingJob,
    DocumentStatus,
    Education,
    EntityStatus,
    EntityType,
    Experience,
    ExtractedEntity,
    KnowledgeDocument,
    ParsedResumeSection,
    ProfileSkill,
    Skill,
    TalentProfile,
)
from app.schemas.documents import (
    ApplyResult,
    BulkReview,
    DocumentDetail,
    DocumentOut,
    DocumentUpdate,
    EntityCounts,
    EntityOut,
    EntityUpdate,
    RunOut,
    SectionOut,
    is_complete,
    validate_value,
)
from app.services.access import HIRING_ROLES, membership
from app.services.audit import audit
from app.services.skills import resolve_skills
from app.services.storage import get_storage

router = APIRouter(tags=["documents"])
logger = logging.getLogger("nuvra.documents")

POLICY_VERSION = "2026-12"
ERROR_MESSAGES = {
    **FAILURE_MESSAGES,
    "encrypted_pdf": "This PDF is password-protected. Upload an unlocked copy.",
    "too_many_pages": "This file has too many pages for a CV.",
    "no_text_found": "We couldn't find readable text. Try a clearer scan or a text-based PDF.",
    "corrupt_file": "We couldn't open this file. It may be damaged.",
    "empty_document": "This file has no pages.",
    "unsupported_file_type": "This file type isn't supported.",
}


# ── Helpers ────────────────────────────────────────────────────────────────────


async def _own(db, user_id: uuid.UUID, document_id: uuid.UUID) -> Document:
    doc = await db.get(Document, document_id)
    if doc is None or doc.owner_user_id != user_id:
        raise NotFound("Document not found.")
    return doc


async def _counts(db, ids: list[uuid.UUID]) -> dict[uuid.UUID, EntityCounts]:
    out = {i: EntityCounts() for i in ids}
    if not ids:
        return out
    rows = await db.execute(
        select(ExtractedEntity.document_id, ExtractedEntity.status, func.count())
        .where(ExtractedEntity.document_id.in_(ids))
        .group_by(ExtractedEntity.document_id, ExtractedEntity.status)
    )
    for doc_id, status, n in rows:
        c = out[doc_id]
        c.total += n
        key = "accepted" if status in (EntityStatus.ACCEPTED, EntityStatus.EDITED) else status.value
        setattr(c, key, getattr(c, key) + n)
    return out


async def _assistant_enabled(db, ids: list[uuid.UUID]) -> set[uuid.UUID]:
    if not ids:
        return set()
    rows = await db.scalars(
        select(KnowledgeDocument.source_document_id).where(
            KnowledgeDocument.source_document_id.in_(ids)
        )
    )
    return set(rows.all())


def _out(doc: Document, counts: EntityCounts | None = None) -> dict:
    return {
        "id": doc.id,
        "label": doc.label,
        "is_primary": doc.is_primary,
        "filename": doc.filename,
        "content_type": doc.content_type,
        "size_bytes": doc.size_bytes,
        "status": doc.status.value,
        "scan_status": doc.scan_status.value,
        "error_code": doc.error_code,
        "error_message": ERROR_MESSAGES.get(doc.error_code) if doc.error_code else None,
        "page_count": doc.page_count,
        "pages": doc.pages or [],
        "counts": counts or EntityCounts(),
        "created_at": doc.created_at,
        "processed_at": doc.processed_at,
    }


def _entity_out(e: ExtractedEntity) -> EntityOut:
    return EntityOut(
        id=e.id,
        entity_type=e.entity_type.value,
        value=e.value,
        corrected_value=e.corrected_value,
        evidence=e.evidence,
        confidence=float(e.confidence),
        page=e.page,
        status=e.status.value,
        section_id=e.section_id,
    )


async def _detail(db, doc: Document) -> DocumentDetail:
    sections = (
        await db.scalars(
            select(ParsedResumeSection)
            .where(ParsedResumeSection.document_id == doc.id)
            .order_by(ParsedResumeSection.position)
        )
    ).all()
    entities = (
        await db.scalars(
            select(ExtractedEntity)
            .where(ExtractedEntity.document_id == doc.id)
            .order_by(ExtractedEntity.position)
        )
    ).all()
    runs = (
        await db.scalars(
            select(DocumentProcessingJob)
            .where(DocumentProcessingJob.document_id == doc.id)
            .order_by(DocumentProcessingJob.created_at.desc())
            .limit(10)
        )
    ).all()
    counts = (await _counts(db, [doc.id]))[doc.id]
    return DocumentDetail(
        **_out(doc, counts),
        assistant_enabled=bool(await _assistant_enabled(db, [doc.id])),
        scan_engine=doc.scan_engine,
        scan_findings=doc.scan_findings or [],
        parser_version=doc.parser_version,
        sections=[
            SectionOut(id=s.id, kind=s.kind, heading=s.heading, content=s.content, page=s.page)
            for s in sections
        ],
        entities=[_entity_out(e) for e in entities],
        runs=[
            RunOut(
                id=r.id,
                status=r.status.value,
                attempt=r.attempt,
                error_code=r.error_code,
                started_at=r.started_at,
                finished_at=r.finished_at,
                metrics=r.metrics or {},
            )
            for r in runs
        ],
    )


async def _run_inline(document_id: uuid.UUID) -> None:
    async with get_sessionmaker()() as db:
        await process_document(db, document_id)


def _dispatch(background: BackgroundTasks, document_id: uuid.UUID) -> None:
    if get_settings().document_processing == "inline":
        background.add_task(_run_inline, document_id)
        return
    try:
        from app.worker.tasks import process_document as task

        task.delay(str(document_id))
    except Exception:  # noqa: BLE001 - broker down: still process, just in-process
        logger.warning("document_queue_unavailable", extra={"document_id": str(document_id)})
        background.add_task(_run_inline, document_id)


async def _serve(doc: Document) -> Response:
    if doc.status == DocumentStatus.QUARANTINED:
        raise AppError(
            "This file failed our safety checks and can't be downloaded.",
            code="quarantined",
            status_code=409,
        )
    storage = get_storage()
    url = storage.signed_url(doc.storage_key, filename=doc.filename, content_type=doc.content_type)
    if url:
        return RedirectResponse(url, status_code=307)
    data = await storage.get(doc.storage_key)
    return Response(
        content=data,
        media_type=doc.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{doc.filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


# ── Upload & list ──────────────────────────────────────────────────────────────


@router.post("/documents", response_model=DocumentOut, status_code=201, summary="Upload a CV")
async def upload_document(
    principal: CurrentPrincipal,
    db: DB,
    ctx: Ctx,
    background: BackgroundTasks,
    file: Annotated[UploadFile, File(description="PDF, DOCX, PNG or JPEG")],
    processing_consent: Annotated[bool, Form()] = False,
    label: Annotated[str | None, Form(max_length=80)] = None,
) -> DocumentOut:
    user = principal.user
    settings = get_settings()
    if not processing_consent:
        raise AppError(
            "Confirm that we may process this file to extract your details.",
            code="consent_required",
            status_code=422,
        )
    limit, window = settings.rate_limit_upload
    await enforce_rate_limit("upload", str(user.id), limit, window)
    owned = await db.scalar(select(func.count()).where(Document.owner_user_id == user.id))
    if (owned or 0) >= settings.max_documents_per_user:
        raise Conflict(
            f"You can keep up to {settings.max_documents_per_user} CVs. Delete one to upload another.",
            code="document_limit",
        )

    data = await file.read(settings.upload_max_bytes + 1)
    if len(data) > settings.upload_max_bytes:
        raise AppError(
            f"Files can be up to {settings.upload_max_bytes // (1024 * 1024)} MB.",
            code="file_too_large",
            status_code=413,
        )
    if not data:
        raise AppError("The file is empty.", code="empty_file", status_code=422)
    try:
        sniffed = sniff(data)
    except UploadRejected as exc:
        raise AppError(exc.message, code=exc.code, status_code=415) from exc

    doc_id = uuid.uuid4()
    filename = clean_filename(file.filename, sniffed.extension)
    has_primary = await db.scalar(
        select(func.count()).where(Document.owner_user_id == user.id, Document.is_primary)
    )
    doc = Document(
        id=doc_id,
        owner_user_id=user.id,
        label=(label or "").strip() or filename.rsplit(".", 1)[0][:80],
        is_primary=not has_primary,
        filename=filename,
        content_type=sniffed.content_type,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        storage_key=f"documents/{user.id.hex}/{doc_id.hex}",
    )
    await get_storage().put(doc.storage_key, data, sniffed.content_type)
    db.add(doc)
    db.add(
        DocumentConsent(
            user_id=user.id,
            document_id=doc_id,
            purpose="cv_processing",
            granted=True,
            policy_version=POLICY_VERSION,
        )
    )
    audit(
        db,
        "document.uploaded",
        actor_id=user.id,
        target_type="document",
        target_id=str(doc_id),
        ip=ctx.ip,
        request_id=ctx.request_id,
        content_type=sniffed.content_type,
        size_bytes=len(data),
    )
    await db.commit()
    _dispatch(background, doc_id)
    return DocumentOut(**_out(doc))


@router.get("/documents", response_model=list[DocumentOut], summary="My CVs")
async def list_documents(principal: CurrentPrincipal, db: DB) -> list[DocumentOut]:
    docs = (
        await db.scalars(
            select(Document)
            .where(Document.owner_user_id == principal.user.id)
            .order_by(Document.is_primary.desc(), Document.created_at.desc())
        )
    ).all()
    counts = await _counts(db, [d.id for d in docs])
    enabled = await _assistant_enabled(db, [d.id for d in docs])
    return [DocumentOut(**_out(d, counts[d.id]), assistant_enabled=d.id in enabled) for d in docs]


@router.get("/documents/{document_id}", response_model=DocumentDetail, summary="CV detail")
async def get_document(document_id: uuid.UUID, principal: CurrentPrincipal, db: DB):
    return await _detail(db, await _own(db, principal.user.id, document_id))


@router.patch("/documents/{document_id}", response_model=DocumentOut, summary="Rename / primary")
async def update_document(
    document_id: uuid.UUID, data: DocumentUpdate, principal: CurrentPrincipal, db: DB
) -> DocumentOut:
    doc = await _own(db, principal.user.id, document_id)
    if data.label is not None:
        doc.label = data.label.strip()
    if data.is_primary:
        await db.execute(
            update(Document)
            .where(Document.owner_user_id == doc.owner_user_id, Document.id != doc.id)
            .values(is_primary=False)
        )
        doc.is_primary = True
    await db.commit()
    counts = await _counts(db, [doc.id])
    return DocumentOut(**_out(doc, counts[doc.id]))


@router.delete("/documents/{document_id}", status_code=204, summary="Delete a CV everywhere")
async def delete_document(
    document_id: uuid.UUID, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> Response:
    user = principal.user
    doc = await _own(db, user.id, document_id)
    was_primary, key = doc.is_primary, doc.storage_key
    await db.delete(doc)
    db.add(
        DocumentConsent(
            user_id=user.id,
            document_id=document_id,
            purpose="cv_processing",
            granted=False,
            policy_version=POLICY_VERSION,
        )
    )
    audit(
        db,
        "document.deleted",
        actor_id=user.id,
        target_type="document",
        target_id=str(document_id),
        ip=ctx.ip,
        request_id=ctx.request_id,
    )
    await db.flush()
    if was_primary:
        newest = await db.scalar(
            select(Document)
            .where(Document.owner_user_id == user.id)
            .order_by(Document.created_at.desc())
            .limit(1)
        )
        if newest is not None:
            newest.is_primary = True
    await db.commit()
    await get_storage().delete(key)
    return Response(status_code=204)


@router.post(
    "/documents/{document_id}/reprocess", response_model=DocumentOut, summary="Process again"
)
async def reprocess_document(
    document_id: uuid.UUID, principal: CurrentPrincipal, db: DB, background: BackgroundTasks
) -> DocumentOut:
    doc = await _own(db, principal.user.id, document_id)
    if doc.status == DocumentStatus.QUARANTINED:
        raise AppError(
            "Quarantined files can't be processed. Upload a clean copy instead.",
            code="quarantined",
            status_code=409,
        )
    if doc.status == DocumentStatus.PROCESSING:
        raise Conflict("This file is already being processed.", code="already_processing")
    limit, window = get_settings().rate_limit_upload
    await enforce_rate_limit("upload", str(principal.user.id), limit, window)
    doc.status = DocumentStatus.UPLOADED
    doc.error_code = None
    await db.commit()
    _dispatch(background, doc.id)
    return DocumentOut(**_out(doc))


@router.get("/documents/{document_id}/file", summary="Download the original file")
async def download_document(document_id: uuid.UUID, principal: CurrentPrincipal, db: DB):
    return await _serve(await _own(db, principal.user.id, document_id))


# ── Review & correction ────────────────────────────────────────────────────────


@router.patch(
    "/documents/{document_id}/entities/{entity_id}",
    response_model=EntityOut,
    summary="Accept, reject or correct an extracted detail",
)
async def review_entity(
    document_id: uuid.UUID,
    entity_id: uuid.UUID,
    data: EntityUpdate,
    principal: CurrentPrincipal,
    db: DB,
) -> EntityOut:
    doc = await _own(db, principal.user.id, document_id)
    entity = await db.get(ExtractedEntity, entity_id)
    if entity is None or entity.document_id != doc.id:
        raise NotFound("Detail not found.")
    if data.value is not None:
        try:
            entity.corrected_value = validate_value(entity.entity_type.value, data.value)
        except ValueError as exc:
            raise AppError(str(exc), code="invalid_value", status_code=422) from exc
        entity.status = EntityStatus.EDITED
    elif data.status == "accepted":
        effective = entity.corrected_value or entity.value
        if not is_complete(entity.entity_type.value, effective):
            raise AppError(
                "Some required parts are missing. Edit this detail before accepting it.",
                code="incomplete_value",
                status_code=422,
            )
        entity.status = EntityStatus.EDITED if entity.corrected_value else EntityStatus.ACCEPTED
    else:
        entity.status = EntityStatus(data.status)
    await db.commit()
    return _entity_out(entity)


@router.post(
    "/documents/{document_id}/entities/review",
    response_model=DocumentDetail,
    summary="Accept or reject many details at once",
)
async def bulk_review(
    document_id: uuid.UUID, data: BulkReview, principal: CurrentPrincipal, db: DB
) -> DocumentDetail:
    doc = await _own(db, principal.user.id, document_id)
    stmt = select(ExtractedEntity).where(
        ExtractedEntity.document_id == doc.id,
        ExtractedEntity.status.in_(
            [EntityStatus.PENDING, EntityStatus.ACCEPTED, EntityStatus.REJECTED]
        ),
        ExtractedEntity.confidence >= data.min_confidence,
    )
    if data.entity_types:
        stmt = stmt.where(
            ExtractedEntity.entity_type.in_(
                [EntityType(t) for t in data.entity_types if t in EntityType._value2member_map_]
            )
        )
    for entity in (await db.scalars(stmt)).all():
        if data.status == "accepted" and not is_complete(entity.entity_type.value, entity.value):
            continue  # incomplete details need an edit first
        entity.status = EntityStatus(data.status)
    await db.commit()
    return await _detail(db, doc)


# ── Apply to profile ───────────────────────────────────────────────────────────


def _partial_date(value: str | None) -> date | None:
    if not value:
        return None
    year, _, month = value.partition("-")
    return date(int(year), int(month or 1), 1)


@router.post(
    "/documents/{document_id}/apply",
    response_model=ApplyResult,
    summary="Write accepted details to my profile",
)
async def apply_to_profile(
    document_id: uuid.UUID, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> ApplyResult:
    user = principal.user
    doc = await _own(db, user.id, document_id)
    if doc.status != DocumentStatus.READY:
        raise Conflict("This CV isn't ready yet.", code="not_ready")
    entities = (
        await db.scalars(
            select(ExtractedEntity)
            .where(
                ExtractedEntity.document_id == doc.id,
                ExtractedEntity.status.in_([EntityStatus.ACCEPTED, EntityStatus.EDITED]),
            )
            .order_by(ExtractedEntity.position)
        )
    ).all()
    if not entities:
        raise AppError(
            "Accept at least one detail first.", code="nothing_accepted", status_code=422
        )

    profile = await db.get(TalentProfile, user.id)
    if profile is None:
        profile = TalentProfile(user_id=user.id, links={})
        db.add(profile)
        await db.flush()
    have_skills = set(
        await db.scalars(select(ProfileSkill.skill_id).where(ProfileSkill.user_id == user.id))
    )
    experiences = (await db.scalars(select(Experience).where(Experience.user_id == user.id))).all()
    exp_keys = {(e.title.lower(), e.company.lower(), e.start_date) for e in experiences}
    educations = (await db.scalars(select(Education).where(Education.user_id == user.id))).all()
    edu_keys = {(e.institution.lower(), e.degree.lower()) for e in educations}
    next_exp = max((e.position for e in experiences), default=-1) + 1

    applied: dict[str, int] = {}
    skipped: list[dict] = []
    links = dict(profile.links or {})

    def done(entity: ExtractedEntity) -> None:
        entity.status = EntityStatus.APPLIED
        applied[entity.entity_type.value] = applied.get(entity.entity_type.value, 0) + 1

    for entity in entities:
        kind = entity.entity_type
        try:
            value = validate_value(kind.value, entity.corrected_value or entity.value)
        except ValueError as exc:
            skipped.append({"id": str(entity.id), "type": kind.value, "reason": str(exc)})
            continue
        if kind == EntityType.NAME:
            user.full_name = value["name"]
            done(entity)
        elif kind == EntityType.HEADLINE:
            profile.headline = value["headline"]
            done(entity)
        elif kind == EntityType.SUMMARY:
            profile.summary = value["summary"]
            done(entity)
        elif kind == EntityType.LOCATION:
            profile.location = value["location"]
            done(entity)
        elif kind == EntityType.LINK:
            links[value["kind"]] = value["url"]
            done(entity)
        elif kind == EntityType.YEARS_EXPERIENCE:
            profile.years_experience = int(value["years"])
            done(entity)
        elif kind == EntityType.SKILL:
            skill = None
            if value.get("skill_id"):
                try:
                    skill = await db.get(Skill, uuid.UUID(value["skill_id"]))
                except ValueError:
                    skill = None
            if skill is None or (entity.corrected_value and skill.name != value["name"]):
                resolved = await resolve_skills(db, [value["name"]], create=True)
                skill = resolved[0] if resolved else None
            if skill is None:
                skipped.append({"id": str(entity.id), "type": "skill", "reason": "unknown skill"})
                continue
            if skill.id not in have_skills:
                db.add(ProfileSkill(user_id=user.id, skill_id=skill.id, level=3))
                have_skills.add(skill.id)
            done(entity)
        elif kind == EntityType.EXPERIENCE:
            start = _partial_date(value["start"])
            assert start is not None
            key = (value["title"].lower(), value["company"].lower(), start)
            if key not in exp_keys:
                db.add(
                    Experience(
                        user_id=user.id,
                        title=value["title"],
                        company=value["company"],
                        location=value.get("location"),
                        start_date=start,
                        end_date=None if value.get("current") else _partial_date(value.get("end")),
                        description=value.get("description"),
                        position=next_exp,
                    )
                )
                next_exp += 1
                exp_keys.add(key)
            done(entity)
        elif kind == EntityType.EDUCATION:
            key = (value["institution"].lower(), value["degree"].lower())
            if key not in edu_keys:
                db.add(
                    Education(
                        user_id=user.id,
                        institution=value["institution"],
                        degree=value["degree"],
                        field=value.get("field"),
                        start_year=value.get("start_year"),
                        end_year=value.get("end_year"),
                    )
                )
                edu_keys.add(key)
            done(entity)
        else:  # email / phone stay on the CV: the account email is managed in settings
            skipped.append(
                {"id": str(entity.id), "type": kind.value, "reason": "kept on the CV only"}
            )
    profile.links = links
    audit(
        db,
        "document.applied_to_profile",
        actor_id=user.id,
        target_type="document",
        target_id=str(doc.id),
        ip=ctx.ip,
        request_id=ctx.request_id,
        applied=applied,
    )
    await db.commit()
    return ApplyResult(applied=applied, skipped=skipped)


# ── Hiring team access to an applicant's CV ───────────────────────────────────


@router.get("/applications/{application_id}/resume", summary="CV sent with an application")
async def application_resume(application_id: uuid.UUID, principal: CurrentPrincipal, db: DB):
    user = principal.user
    app = await db.get(Application, application_id)
    if app is None:
        raise NotFound("Application not found.")
    if app.applicant_id != user.id:
        member = await membership(db, user.id, app.organization_id)
        if member is None:
            raise NotFound("Application not found.")
        if member.role not in HIRING_ROLES:
            raise AppError(
                "Your role can't open applicant files.",
                code="permission_denied",
                status_code=403,
            )
    doc = await db.get(Document, app.resume_document_id) if app.resume_document_id else None
    if doc is None:
        raise NotFound("No CV is attached to this application.")
    if app.applicant_id != user.id:
        audit(
            db,
            "document.viewed_by_employer",
            actor_id=user.id,
            organization_id=app.organization_id,
            target_type="application",
            target_id=str(app.id),
        )
        await db.commit()
    return await _serve(doc)
