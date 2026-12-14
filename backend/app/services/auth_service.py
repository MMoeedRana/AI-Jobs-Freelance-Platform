"""Authentication business logic: registration, login, refresh rotation, tokens."""

from __future__ import annotations

import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, Conflict, NotAuthenticated
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_opaque_token,
    password_needs_rehash,
    utcnow,
    verify_password,
)
from app.models import (
    AccountType,
    AuthToken,
    ConsentType,
    Organization,
    OrganizationKind,
    OrganizationMember,
    OrgRole,
    TokenPurpose,
    User,
    UserConsent,
    UserSession,
)
from app.schemas.auth import RegisterRequest
from app.services.audit import audit

POLICY_VERSION = "2026-12"


@dataclass
class IssuedTokens:
    access_token: str
    refresh_token: str
    session: UserSession


@dataclass
class ClientContext:
    ip: str | None
    user_agent: str | None
    request_id: str | None


def slugify_org(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "workspace"
    return f"{base}-{secrets.token_hex(3)}"


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    return await db.scalar(
        select(User).where(func.lower(User.email) == email.lower(), User.deleted_at.is_(None))
    )


async def register_user(db: AsyncSession, data: RegisterRequest, ctx: ClientContext) -> User:
    if await get_user_by_email(db, data.email):
        raise Conflict("An account with this email already exists.", code="email_taken")

    user = User(
        email=data.email.lower(),
        full_name=data.full_name,
        password_hash=hash_password(data.password),
        account_type=AccountType(data.account_type),
    )
    db.add(user)
    await db.flush()

    consents = [
        (ConsentType.TERMS, True),
        (ConsentType.PRIVACY, True),
        (ConsentType.AI_PROCESSING, data.ai_processing_consent),
        (ConsentType.MARKETING, data.marketing_consent),
    ]
    for kind, granted in consents:
        db.add(
            UserConsent(
                user_id=user.id,
                consent_type=kind,
                granted=granted,
                policy_version=POLICY_VERSION,
                ip_address=ctx.ip,
            )
        )

    if user.account_type == AccountType.EMPLOYER:
        org_name = data.organization_name or f"{data.full_name.split()[0]}'s workspace"
        org = Organization(
            name=org_name,
            slug=slugify_org(org_name),
            kind=OrganizationKind.HYBRID,
            created_by_id=user.id,
        )
        db.add(org)
        await db.flush()
        db.add(OrganizationMember(organization_id=org.id, user_id=user.id, role=OrgRole.OWNER))
        audit(
            db,
            "organization.created",
            actor_id=user.id,
            organization_id=org.id,
            target_type="organization",
            target_id=str(org.id),
            request_id=ctx.request_id,
        )

    audit(
        db,
        "user.registered",
        actor_id=user.id,
        target_type="user",
        target_id=str(user.id),
        ip=ctx.ip,
        request_id=ctx.request_id,
        account_type=user.account_type.value,
    )
    return user


async def authenticate(db: AsyncSession, email: str, password: str, ctx: ClientContext) -> User:
    user = await get_user_by_email(db, email)
    ok = verify_password(password, user.password_hash if user else None)
    if not user or not ok:
        if user:
            audit(db, "auth.login_failed", actor_id=user.id, ip=ctx.ip, request_id=ctx.request_id)
            await db.commit()
        raise NotAuthenticated("Email or password is incorrect.", code="invalid_credentials")
    if not user.is_active:
        raise AppError("This account is suspended.", code="account_suspended", status_code=403)
    if user.password_hash and password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = utcnow()
    return user


async def issue_session(db: AsyncSession, user: User, ctx: ClientContext) -> IssuedTokens:
    settings = get_settings()
    refresh = new_opaque_token()
    session = UserSession(
        user_id=user.id,
        refresh_token_hash=hash_token(refresh),
        user_agent=(ctx.user_agent or "")[:512] or None,
        ip_address=ctx.ip,
        expires_at=utcnow() + timedelta(days=settings.refresh_token_ttl_days),
    )
    db.add(session)
    await db.flush()
    access, _ = create_access_token(user.id, session.id)
    audit(
        db,
        "auth.session_created",
        actor_id=user.id,
        target_type="session",
        target_id=str(session.id),
        ip=ctx.ip,
        request_id=ctx.request_id,
    )
    return IssuedTokens(access_token=access, refresh_token=refresh, session=session)


async def rotate_refresh(
    db: AsyncSession, refresh_token: str, ctx: ClientContext
) -> tuple[User, IssuedTokens]:
    """Refresh-token rotation with reuse detection.

    If an already-rotated token is presented again, the session is assumed stolen and revoked.
    """
    token_hash = hash_token(refresh_token)
    session = await db.scalar(
        select(UserSession).where(UserSession.refresh_token_hash == token_hash)
    )
    if session is None:
        reused = await db.scalar(
            select(UserSession).where(UserSession.previous_token_hash == token_hash)
        )
        if reused is not None and reused.revoked_at is None:
            reused.revoked_at = utcnow()
            audit(
                db,
                "auth.refresh_reuse_detected",
                actor_id=reused.user_id,
                target_type="session",
                target_id=str(reused.id),
                ip=ctx.ip,
                request_id=ctx.request_id,
            )
            await db.commit()
        raise NotAuthenticated("Session expired. Please sign in again.", code="session_invalid")

    now = utcnow()
    if session.revoked_at is not None or session.expires_at <= now:
        raise NotAuthenticated("Session expired. Please sign in again.", code="session_invalid")
    user = await db.get(User, session.user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise NotAuthenticated("Session expired. Please sign in again.", code="session_invalid")

    new_refresh = new_opaque_token()
    session.previous_token_hash = token_hash
    session.refresh_token_hash = hash_token(new_refresh)
    session.last_used_at = now
    access, _ = create_access_token(user.id, session.id)
    return user, IssuedTokens(access_token=access, refresh_token=new_refresh, session=session)


async def revoke_session(db: AsyncSession, session_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    result = await db.execute(
        update(UserSession)
        .where(
            UserSession.id == session_id,
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=utcnow())
    )
    return (result.rowcount or 0) > 0


async def create_one_time_token(db: AsyncSession, user: User, purpose: TokenPurpose) -> str:
    settings = get_settings()
    ttl = (
        timedelta(hours=settings.email_token_ttl_hours)
        if purpose == TokenPurpose.EMAIL_VERIFICATION
        else timedelta(minutes=settings.password_reset_ttl_minutes)
    )
    # Invalidate older unused tokens of the same purpose.
    await db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user.id, AuthToken.purpose == purpose, AuthToken.used_at.is_(None)
        )
        .values(used_at=utcnow())
    )
    raw = new_opaque_token()
    db.add(
        AuthToken(
            user_id=user.id, purpose=purpose, token_hash=hash_token(raw), expires_at=utcnow() + ttl
        )
    )
    return raw


async def consume_one_time_token(db: AsyncSession, raw: str, purpose: TokenPurpose) -> User:
    token = await db.scalar(
        select(AuthToken)
        .where(AuthToken.token_hash == hash_token(raw), AuthToken.purpose == purpose)
        .with_for_update()
    )
    if token is None or token.used_at is not None or token.expires_at <= utcnow():
        raise AppError("This link is invalid or has expired.", code="token_invalid")
    token.used_at = utcnow()
    user = await db.get(User, token.user_id)
    if user is None:
        raise AppError("This link is invalid or has expired.", code="token_invalid")
    return user


async def organizations_for(db: AsyncSession, user_id: uuid.UUID) -> list[dict]:
    rows = await db.execute(
        select(Organization, OrganizationMember.role)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(OrganizationMember.user_id == user_id)
        .order_by(Organization.created_at)
    )
    return [
        {"id": o.id, "name": o.name, "slug": o.slug, "kind": o.kind.value, "role": role.value}
        for o, role in rows.all()
    ]
