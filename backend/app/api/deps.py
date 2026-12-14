from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotAuthenticated
from app.core.security import ACCESS_COOKIE, decode_access_token, utcnow
from app.db.session import get_db
from app.models import User, UserSession
from app.services.auth_service import ClientContext

DB = Annotated[AsyncSession, Depends(get_db)]


def client_ip(request: Request) -> str | None:
    # Trust X-Forwarded-For only from the first hop configured by the platform proxy.
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip() or None
    return request.client.host if request.client else None


def client_context(request: Request) -> ClientContext:
    return ClientContext(
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
        request_id=getattr(request.state, "request_id", None),
    )


Ctx = Annotated[ClientContext, Depends(client_context)]


@dataclass
class Principal:
    user: User
    session_id: uuid.UUID


async def get_principal(request: Request, db: DB) -> Principal:
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        auth = request.headers.get("authorization", "")
        token = auth[7:] if auth.lower().startswith("bearer ") else None
    payload = decode_access_token(token) if token else None
    if not payload:
        raise NotAuthenticated("Please sign in to continue.")
    try:
        user_id, session_id = uuid.UUID(payload["sub"]), uuid.UUID(payload["sid"])
    except ValueError as exc:
        raise NotAuthenticated("Please sign in to continue.") from exc

    row = await db.execute(
        select(User, UserSession)
        .join(UserSession, UserSession.user_id == User.id)
        .where(User.id == user_id, UserSession.id == session_id)
    )
    found = row.first()
    if not found:
        raise NotAuthenticated("Please sign in to continue.")
    user, session = found
    if (
        session.revoked_at is not None
        or session.expires_at <= utcnow()
        or not user.is_active
        or user.deleted_at is not None
    ):
        raise NotAuthenticated("Your session has ended. Please sign in again.")
    return Principal(user=user, session_id=session_id)


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]


async def get_optional_principal(request: Request, db: DB) -> Principal | None:
    """Public endpoints that personalise output when a valid session is present."""
    try:
        return await get_principal(request, db)
    except NotAuthenticated:
        return None


OptionalPrincipal = Annotated[Principal | None, Depends(get_optional_principal)]
