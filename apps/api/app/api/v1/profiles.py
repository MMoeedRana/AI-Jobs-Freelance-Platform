"""Talent profiles, experience, education and skills autocomplete."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Response
from sqlalchemy import any_, delete, func, or_, select

from app.api.deps import DB, Ctx, CurrentPrincipal
from app.core.errors import NotFound
from app.models import (
    Application,
    Availability,
    Education,
    Experience,
    PayPeriod,
    ProfileSkill,
    ProfileVisibility,
    Proposal,
    Skill,
    TalentProfile,
    User,
)
from app.schemas.marketplace import (
    EducationIn,
    EducationOut,
    ExperienceIn,
    ExperienceOut,
    ProfileIn,
    ProfileOut,
    ProfileSkillOut,
    SkillOut,
)
from app.services.access import member_org_ids
from app.services.audit import audit
from app.services.marketplace import completeness_score
from app.services.skills import resolve_skills

router = APIRouter(tags=["profiles"])


async def _profile_out(db, user: User) -> ProfileOut:
    prof = await db.get(TalentProfile, user.id)
    skill_rows = await db.execute(
        select(Skill, ProfileSkill.level)
        .join(ProfileSkill, ProfileSkill.skill_id == Skill.id)
        .where(ProfileSkill.user_id == user.id)
        .order_by(ProfileSkill.level.desc(), Skill.name)
    )
    skills = [
        ProfileSkillOut(id=s.id, name=s.name, slug=s.slug, category=s.category, level=lvl)
        for s, lvl in skill_rows.all()
    ]
    exps = (
        await db.scalars(
            select(Experience)
            .where(Experience.user_id == user.id)
            .order_by(Experience.end_date.desc().nulls_first(), Experience.start_date.desc())
        )
    ).all()
    edus = (
        await db.scalars(
            select(Education)
            .where(Education.user_id == user.id)
            .order_by(Education.end_year.desc().nulls_first())
        )
    ).all()
    base = {
        "user_id": user.id,
        "full_name": user.full_name,
        "skills": skills,
        "experiences": [ExperienceOut.model_validate(e) for e in exps],
        "educations": [EducationOut.model_validate(e) for e in edus],
        "completeness": completeness_score(prof, len(skills), len(exps), len(edus)),
        "exists": prof is not None,
    }
    if prof:
        base.update(
            headline=prof.headline,
            summary=prof.summary,
            location=prof.location,
            timezone=prof.timezone,
            workplace_preferences=prof.workplace_preferences,
            open_to_freelance=prof.open_to_freelance,
            open_to_jobs=prof.open_to_jobs,
            availability=prof.availability.value,
            years_experience=prof.years_experience,
            expected_pay_min=prof.expected_pay_min,
            expected_pay_max=prof.expected_pay_max,
            currency=prof.currency,
            pay_period=prof.pay_period.value,
            visibility=prof.visibility.value,
            links=prof.links,
        )
    return ProfileOut(**base)


@router.get("/me/profile", response_model=ProfileOut, summary="My talent profile")
async def my_profile(principal: CurrentPrincipal, db: DB) -> ProfileOut:
    return await _profile_out(db, principal.user)


@router.put("/me/profile", response_model=ProfileOut, summary="Create or update my profile")
async def save_profile(
    data: ProfileIn, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> ProfileOut:
    user = principal.user
    prof = await db.get(TalentProfile, user.id)
    if prof is None:
        prof = TalentProfile(user_id=user.id)
        db.add(prof)
    fields = data.model_dump(exclude={"skills"})
    fields["availability"] = Availability(fields["availability"])
    fields["pay_period"] = PayPeriod(fields["pay_period"])
    fields["visibility"] = ProfileVisibility(fields["visibility"])
    for key, value in fields.items():
        setattr(prof, key, value)

    await db.execute(delete(ProfileSkill).where(ProfileSkill.user_id == user.id))
    levels: dict[uuid.UUID, int] = {}
    for item in data.skills:
        for skill in await resolve_skills(db, [item.name]):
            levels.setdefault(skill.id, item.level)
    for skill_id, level in levels.items():
        db.add(ProfileSkill(user_id=user.id, skill_id=skill_id, level=level))
    audit(
        db,
        "profile.updated",
        actor_id=user.id,
        target_type="user",
        target_id=str(user.id),
        ip=ctx.ip,
    )
    await db.commit()
    return await _profile_out(db, user)


# ── Experience / education ─────────────────────────────────────────────────────


async def _own(db, model, item_id: uuid.UUID, user_id: uuid.UUID):
    item = await db.get(model, item_id)
    if item is None or item.user_id != user_id:
        raise NotFound("Item not found.")
    return item


@router.post("/me/experiences", response_model=ExperienceOut, status_code=201)
async def add_experience(data: ExperienceIn, principal: CurrentPrincipal, db: DB) -> ExperienceOut:
    item = Experience(user_id=principal.user.id, **data.model_dump())
    db.add(item)
    await db.commit()
    return ExperienceOut.model_validate(item)


@router.put("/me/experiences/{item_id}", response_model=ExperienceOut)
async def update_experience(
    item_id: uuid.UUID, data: ExperienceIn, principal: CurrentPrincipal, db: DB
) -> ExperienceOut:
    item = await _own(db, Experience, item_id, principal.user.id)
    for k, v in data.model_dump().items():
        setattr(item, k, v)
    await db.commit()
    return ExperienceOut.model_validate(item)


@router.delete("/me/experiences/{item_id}", status_code=204)
async def delete_experience(item_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Response:
    await db.delete(await _own(db, Experience, item_id, principal.user.id))
    await db.commit()
    return Response(status_code=204)


@router.post("/me/educations", response_model=EducationOut, status_code=201)
async def add_education(data: EducationIn, principal: CurrentPrincipal, db: DB) -> EducationOut:
    item = Education(user_id=principal.user.id, **data.model_dump())
    db.add(item)
    await db.commit()
    return EducationOut.model_validate(item)


@router.put("/me/educations/{item_id}", response_model=EducationOut)
async def update_education(
    item_id: uuid.UUID, data: EducationIn, principal: CurrentPrincipal, db: DB
) -> EducationOut:
    item = await _own(db, Education, item_id, principal.user.id)
    for k, v in data.model_dump().items():
        setattr(item, k, v)
    await db.commit()
    return EducationOut.model_validate(item)


@router.delete("/me/educations/{item_id}", status_code=204)
async def delete_education(item_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Response:
    await db.delete(await _own(db, Education, item_id, principal.user.id))
    await db.commit()
    return Response(status_code=204)


# ── Viewing other people's profiles ────────────────────────────────────────────


async def _can_view(db, viewer: User, owner_id: uuid.UUID, visibility: ProfileVisibility) -> bool:
    if viewer.id == owner_id or visibility == ProfileVisibility.PUBLIC:
        return True
    if visibility == ProfileVisibility.REGISTERED:
        return True
    orgs = await member_org_ids(db, viewer.id)
    if visibility == ProfileVisibility.EMPLOYERS and orgs:
        return True
    if not orgs:
        return False
    # Applying / proposing shares the profile with that organisation, whatever the setting.
    shared = await db.scalar(
        select(func.count())
        .select_from(Application)
        .where(Application.applicant_id == owner_id, Application.organization_id.in_(orgs))
    )
    if shared:
        return True
    shared = await db.scalar(
        select(func.count())
        .select_from(Proposal)
        .where(Proposal.freelancer_id == owner_id, Proposal.organization_id.in_(orgs))
    )
    return bool(shared)


@router.get("/talent/{user_id}", response_model=ProfileOut, summary="View a talent profile")
async def view_profile(user_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> ProfileOut:
    owner = await db.get(User, user_id)
    if owner is None or not owner.is_active or owner.deleted_at is not None:
        raise NotFound("Profile not found.")
    prof = await db.get(TalentProfile, user_id)
    visibility = prof.visibility if prof else ProfileVisibility.EMPLOYERS
    if not await _can_view(db, principal.user, user_id, visibility):
        raise NotFound("Profile not found.")
    out = await _profile_out(db, owner)
    return out


# ── Skills taxonomy ────────────────────────────────────────────────────────────


@router.get("/skills", response_model=list[SkillOut], summary="Skills autocomplete")
async def search_skills(
    db: DB, q: str = Query(default="", max_length=60), limit: int = Query(default=12, ge=1, le=50)
) -> list[SkillOut]:
    stmt = select(Skill)
    term = q.strip().lower()
    if term:
        like = f"{term.replace('%', '').replace('_', '')}%"
        stmt = stmt.where(
            or_(
                func.lower(Skill.name).like(like),
                func.lower(Skill.name).like(f"% {like}"),
                any_(Skill.aliases) == term,
            )
        ).order_by(func.length(Skill.name), Skill.name)
    else:
        stmt = stmt.where(Skill.category != "other").order_by(Skill.name)
    rows = await db.scalars(stmt.limit(limit))
    return [SkillOut.model_validate(s) for s in rows.all()]


# Re-exported so other routers can rebuild a profile view.
profile_out = _profile_out
