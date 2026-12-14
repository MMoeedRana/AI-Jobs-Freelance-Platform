from __future__ import annotations

import uuid

from fastapi import APIRouter, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.api.deps import DB, Ctx, CurrentPrincipal
from app.core.config import get_settings
from app.core.errors import NotAuthenticated, NotFound
from app.core.redis import enforce_rate_limit
from app.core.security import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    hash_password,
    new_csrf_token,
    utcnow,
)
from app.models import TokenPurpose, User, UserSession
from app.schemas.auth import (
    EmailRequest,
    LoginRequest,
    MessageOut,
    RegisterRequest,
    ResetPasswordRequest,
    SessionOut,
    TokenRequest,
    UserOut,
)
from app.services import auth_service as svc
from app.services.audit import audit
from app.services.email import get_email_sender

router = APIRouter(prefix="/auth", tags=["auth"])

SIGNED_IN_COOKIE = "nv_signed_in"  # non-secret hint for the web proxy; API never trusts it


def _set_auth_cookies(response: Response, tokens: svc.IssuedTokens) -> None:
    s = get_settings()
    common = {"secure": s.cookie_secure, "samesite": "lax", "domain": s.cookie_domain}
    refresh_age = s.refresh_token_ttl_days * 86400
    response.set_cookie(
        ACCESS_COOKIE,
        tokens.access_token,
        httponly=True,
        path="/",
        max_age=s.access_token_ttl_minutes * 60,
        **common,
    )
    response.set_cookie(
        REFRESH_COOKIE,
        tokens.refresh_token,
        httponly=True,
        path=f"{s.api_prefix}/auth",
        max_age=refresh_age,
        **common,
    )
    response.set_cookie(
        SIGNED_IN_COOKIE, "1", httponly=True, path="/", max_age=refresh_age, **common
    )


def _clear_auth_cookies(response: Response) -> None:
    s = get_settings()
    for name, path in (
        (ACCESS_COOKIE, "/"),
        (REFRESH_COOKIE, f"{s.api_prefix}/auth"),
        (SIGNED_IN_COOKIE, "/"),
    ):
        response.delete_cookie(name, path=path, domain=s.cookie_domain)


async def _user_out(db, user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        account_type=user.account_type.value,
        platform_role=user.platform_role.value,
        email_verified=user.email_verified_at is not None,
        created_at=user.created_at,
        organizations=await svc.organizations_for(db, user.id),
    )


async def _send_verification(db, user: User) -> None:
    raw = await svc.create_one_time_token(db, user, TokenPurpose.EMAIL_VERIFICATION)
    link = f"{get_settings().web_origin}/verify-email?token={raw}"
    await get_email_sender().send(
        user.email, "Verify your Nuvra email", f"Confirm your email: {link}"
    )


@router.get("/csrf", response_model=MessageOut, summary="Issue a CSRF token cookie")
async def csrf(request: Request, response: Response) -> MessageOut:
    s = get_settings()
    token = request.cookies.get(CSRF_COOKIE) or new_csrf_token()
    response.set_cookie(
        CSRF_COOKIE,
        token,
        httponly=False,
        secure=s.cookie_secure,
        samesite="lax",
        path="/",
        domain=s.cookie_domain,
        max_age=7 * 86400,
    )
    return MessageOut(message="ok")


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(data: RegisterRequest, response: Response, db: DB, ctx: Ctx) -> UserOut:
    limit, window = get_settings().rate_limit_auth
    await enforce_rate_limit("register", ctx.ip or "unknown", limit, window)
    user = await svc.register_user(db, data, ctx)
    await _send_verification(db, user)
    tokens = await svc.issue_session(db, user, ctx)
    await db.commit()
    _set_auth_cookies(response, tokens)
    return await _user_out(db, user)


@router.post("/login", response_model=UserOut)
async def login(data: LoginRequest, response: Response, db: DB, ctx: Ctx) -> UserOut:
    limit, window = get_settings().rate_limit_auth
    await enforce_rate_limit("login-ip", ctx.ip or "unknown", limit, window)
    await enforce_rate_limit("login-email", data.email.lower(), limit, window * 5)
    user = await svc.authenticate(db, data.email, data.password, ctx)
    tokens = await svc.issue_session(db, user, ctx)
    await db.commit()
    _set_auth_cookies(response, tokens)
    return await _user_out(db, user)


@router.post("/refresh", response_model=UserOut)
async def refresh(request: Request, response: Response, db: DB, ctx: Ctx):
    raw = request.cookies.get(REFRESH_COOKIE)
    try:
        if not raw:
            raise NotAuthenticated("Please sign in to continue.")
        user, tokens = await svc.rotate_refresh(db, raw, ctx)
    except NotAuthenticated as exc:
        # Build the 401 ourselves so the stale cookies are cleared on the same response.
        failed = JSONResponse(
            {
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "request_id": ctx.request_id,
                    "details": None,
                }
            },
            status_code=401,
        )
        _clear_auth_cookies(failed)
        return failed
    await db.commit()
    _set_auth_cookies(response, tokens)
    return await _user_out(db, user)


@router.post("/logout", response_model=MessageOut)
async def logout(principal: CurrentPrincipal, response: Response, db: DB, ctx: Ctx) -> MessageOut:
    await svc.revoke_session(db, principal.session_id, principal.user.id)
    audit(
        db,
        "auth.logout",
        actor_id=principal.user.id,
        target_type="session",
        target_id=str(principal.session_id),
        ip=ctx.ip,
        request_id=ctx.request_id,
    )
    await db.commit()
    _clear_auth_cookies(response)
    return MessageOut(message="Signed out.")


@router.get("/me", response_model=UserOut)
async def me(principal: CurrentPrincipal, db: DB) -> UserOut:
    return await _user_out(db, principal.user)


@router.post("/verify-email", response_model=MessageOut)
async def verify_email(data: TokenRequest, db: DB, ctx: Ctx) -> MessageOut:
    user = await svc.consume_one_time_token(db, data.token, TokenPurpose.EMAIL_VERIFICATION)
    if user.email_verified_at is None:
        user.email_verified_at = utcnow()
        audit(db, "user.email_verified", actor_id=user.id, ip=ctx.ip, request_id=ctx.request_id)
    await db.commit()
    return MessageOut(message="Email verified.")


@router.post("/resend-verification", response_model=MessageOut)
async def resend_verification(principal: CurrentPrincipal, db: DB, ctx: Ctx) -> MessageOut:
    await enforce_rate_limit("resend-verify", str(principal.user.id), 3, 600)
    if principal.user.email_verified_at is None:
        await _send_verification(db, principal.user)
        await db.commit()
    return MessageOut(message="If your email is unverified, a new link is on its way.")


@router.post("/forgot-password", response_model=MessageOut)
async def forgot_password(data: EmailRequest, db: DB, ctx: Ctx) -> MessageOut:
    await enforce_rate_limit("forgot", ctx.ip or "unknown", 5, 900)
    user = await svc.get_user_by_email(db, data.email)
    if user and user.is_active:
        raw = await svc.create_one_time_token(db, user, TokenPurpose.PASSWORD_RESET)
        link = f"{get_settings().web_origin}/reset-password?token={raw}"
        await get_email_sender().send(
            user.email, "Reset your Nuvra password", f"Reset link: {link}"
        )
        audit(
            db,
            "auth.password_reset_requested",
            actor_id=user.id,
            ip=ctx.ip,
            request_id=ctx.request_id,
        )
        await db.commit()
    # Same response whether or not the account exists (prevents account enumeration).
    return MessageOut(message="If an account exists for that email, a reset link has been sent.")


@router.post("/reset-password", response_model=MessageOut)
async def reset_password(data: ResetPasswordRequest, db: DB, ctx: Ctx) -> MessageOut:
    user = await svc.consume_one_time_token(db, data.token, TokenPurpose.PASSWORD_RESET)
    user.password_hash = hash_password(data.password)
    # Sign out everywhere after a password change.
    sessions = await db.scalars(
        select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
    )
    for s in sessions:
        s.revoked_at = utcnow()
    audit(db, "auth.password_reset", actor_id=user.id, ip=ctx.ip, request_id=ctx.request_id)
    await db.commit()
    return MessageOut(message="Password updated. Please sign in with your new password.")


@router.get("/sessions", response_model=list[SessionOut])
async def list_sessions(principal: CurrentPrincipal, db: DB) -> list[SessionOut]:
    rows = await db.scalars(
        select(UserSession)
        .where(
            UserSession.user_id == principal.user.id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > utcnow(),
        )
        .order_by(UserSession.last_used_at.desc())
    )
    return [
        SessionOut(
            id=s.id,
            user_agent=s.user_agent,
            ip_address=str(s.ip_address) if s.ip_address else None,
            created_at=s.created_at,
            last_used_at=s.last_used_at,
            current=s.id == principal.session_id,
        )
        for s in rows
    ]


@router.delete("/sessions/{session_id}", response_model=MessageOut)
async def revoke(
    session_id: uuid.UUID, principal: CurrentPrincipal, db: DB, ctx: Ctx
) -> MessageOut:
    if not await svc.revoke_session(db, session_id, principal.user.id):
        raise NotFound("Session not found.")
    audit(
        db,
        "auth.session_revoked",
        actor_id=principal.user.id,
        target_type="session",
        target_id=str(session_id),
        ip=ctx.ip,
        request_id=ctx.request_id,
    )
    await db.commit()
    return MessageOut(message="Session revoked.")
