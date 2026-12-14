"""Conversations (one per application/proposal), messages and in-app notifications."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Query
from sqlalchemy import and_, func, select, update

from app.api.deps import DB, CurrentPrincipal
from app.core.config import get_settings
from app.core.errors import PermissionDenied
from app.core.redis import enforce_rate_limit
from app.core.security import utcnow
from app.models import (
    Application,
    Conversation,
    ConversationParticipant,
    Message,
    Notification,
    Proposal,
    User,
)
from app.schemas.marketplace import (
    ChatMessageOut,
    ConversationOut,
    MarkRead,
    MessageIn,
    NotificationOut,
)
from app.services import marketplace as mk
from app.services.access import member_org_ids
from app.services.messaging import conversation_access, ensure_participant
from app.services.notify import notify

router = APIRouter(tags=["messaging"])


async def _talent_for(db, conv: Conversation) -> User | None:
    if conv.application_id:
        app = await db.get(Application, conv.application_id)
        return await db.get(User, app.applicant_id) if app else None
    if conv.proposal_id:
        prop = await db.get(Proposal, conv.proposal_id)
        return await db.get(User, prop.freelancer_id) if prop else None
    return None


async def _unread_total(db, user_id: uuid.UUID) -> int:
    return (
        await db.scalar(
            select(func.count())
            .select_from(Message)
            .join(
                ConversationParticipant,
                ConversationParticipant.conversation_id == Message.conversation_id,
            )
            .where(
                ConversationParticipant.user_id == user_id,
                Message.sender_id != user_id,
                func.coalesce(ConversationParticipant.last_read_at, datetime(1970, 1, 1))
                < Message.created_at,
            )
        )
        or 0
    )


@router.get("/conversations", response_model=list[ConversationOut], summary="My inbox")
async def list_conversations(principal: CurrentPrincipal, db: DB) -> list[ConversationOut]:
    user = principal.user
    rows = (
        await db.execute(
            select(Conversation, ConversationParticipant.last_read_at)
            .join(
                ConversationParticipant, ConversationParticipant.conversation_id == Conversation.id
            )
            .where(ConversationParticipant.user_id == user.id)
            .order_by(Conversation.last_message_at.desc())
            .limit(100)
        )
    ).all()
    if not rows:
        return []
    return await _conversations_out(db, user, rows)


async def _conversations_out(db, user: User, rows) -> list[ConversationOut]:
    convs = [c for c, _ in rows]
    orgs = await mk.orgs_by_id(db, {c.organization_id for c in convs})
    my_orgs = await member_org_ids(db, user.id)
    out = []
    for conv, last_read in rows:
        last = await db.scalar(
            select(Message.body)
            .where(Message.conversation_id == conv.id)
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        unread = await db.scalar(
            select(func.count())
            .select_from(Message)
            .where(
                Message.conversation_id == conv.id,
                Message.sender_id != user.id,
                *([Message.created_at > last_read] if last_read else []),
            )
        )
        if conv.organization_id in my_orgs:
            talent = await _talent_for(db, conv)
            counterpart = talent.full_name if talent else "Candidate"
        else:
            counterpart = orgs[conv.organization_id].name
        out.append(
            ConversationOut(
                id=conv.id,
                subject=conv.subject,
                context="application" if conv.application_id else "proposal",
                context_id=conv.application_id or conv.proposal_id,
                organization=mk.org_public(orgs[conv.organization_id]),
                counterpart=counterpart,
                last_message=(last[:160] if last else None),
                last_message_at=conv.last_message_at,
                unread=unread or 0,
            )
        )
    return out


@router.get("/conversations/{conv_id}", response_model=ConversationOut, summary="One conversation")
async def get_conversation(
    conv_id: uuid.UUID, principal: CurrentPrincipal, db: DB
) -> ConversationOut:
    conv, _ = await conversation_access(db, principal.user, conv_id)
    part = await db.get(ConversationParticipant, (conv.id, principal.user.id))
    return (
        await _conversations_out(db, principal.user, [(conv, part.last_read_at if part else None)])
    )[0]


@router.get(
    "/conversations/{conv_id}/messages",
    response_model=list[ChatMessageOut],
    summary="Messages in a thread",
)
async def list_messages(
    conv_id: uuid.UUID,
    principal: CurrentPrincipal,
    db: DB,
    after: datetime | None = None,
    limit: int = Query(default=100, ge=1, le=200),
) -> list[ChatMessageOut]:
    conv, _ = await conversation_access(db, principal.user, conv_id)
    stmt = (
        select(Message, User.full_name)
        .outerjoin(User, User.id == Message.sender_id)
        .where(Message.conversation_id == conv.id)
    )
    if after:
        stmt = stmt.where(Message.created_at > after)
    rows = (await db.execute(stmt.order_by(Message.created_at.desc()).limit(limit))).all()
    return [
        ChatMessageOut(
            id=m.id,
            body=m.body,
            created_at=m.created_at,
            sender_id=m.sender_id,
            sender_name=name,
            mine=m.sender_id == principal.user.id,
        )
        for m, name in reversed(rows)
    ]


@router.post(
    "/conversations/{conv_id}/messages",
    response_model=ChatMessageOut,
    status_code=201,
    summary="Send a message",
)
async def send_message(
    conv_id: uuid.UUID, data: MessageIn, principal: CurrentPrincipal, db: DB
) -> ChatMessageOut:
    user = principal.user
    limit, window = get_settings().rate_limit_write
    await enforce_rate_limit("write", str(user.id), limit, window)
    conv, can_send = await conversation_access(db, user, conv_id)
    if not can_send:
        raise PermissionDenied("Your workspace role is read-only.")
    part = await ensure_participant(db, conv.id, user.id)
    now = utcnow()
    msg = Message(conversation_id=conv.id, sender_id=user.id, body=data.body, created_at=now)
    db.add(msg)
    conv.last_message_at = now
    part.last_read_at = now
    others = (
        await db.scalars(
            select(ConversationParticipant.user_id).where(
                ConversationParticipant.conversation_id == conv.id,
                ConversationParticipant.user_id != user.id,
            )
        )
    ).all()
    # One unread "new message" notification per thread per person — no spam.
    already = set(
        (
            await db.scalars(
                select(Notification.user_id).where(
                    Notification.kind == "message.received",
                    Notification.read_at.is_(None),
                    Notification.data["conversation_id"].astext == str(conv.id),
                )
            )
        ).all()
    )
    notify(
        db,
        [o for o in others if o not in already],
        kind="message.received",
        title=f"New message · {conv.subject}",
        body=f"{user.full_name}: {data.body[:120]}",
        link=f"/app/messages?c={conv.id}",
        conversation_id=conv.id,
    )
    await db.commit()
    return ChatMessageOut(
        id=msg.id,
        body=msg.body,
        created_at=msg.created_at,
        sender_id=user.id,
        sender_name=user.full_name,
        mine=True,
    )


@router.post("/conversations/{conv_id}/read", status_code=204, summary="Mark a thread read")
async def mark_conversation_read(conv_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> None:
    conv, _ = await conversation_access(db, principal.user, conv_id)
    part = await db.get(ConversationParticipant, (conv.id, principal.user.id))
    if part:
        part.last_read_at = utcnow()
    await db.execute(
        update(Notification)
        .where(
            Notification.user_id == principal.user.id,
            Notification.read_at.is_(None),
            Notification.kind == "message.received",
            Notification.data["conversation_id"].astext == str(conv.id),
        )
        .values(read_at=utcnow())
    )
    await db.commit()


# ── Notifications ──────────────────────────────────────────────────────────────


@router.get("/notifications", response_model=list[NotificationOut], summary="My notifications")
async def list_notifications(
    principal: CurrentPrincipal,
    db: DB,
    unread_only: bool = False,
    limit: int = Query(default=30, ge=1, le=100),
) -> list[NotificationOut]:
    stmt = select(Notification).where(Notification.user_id == principal.user.id)
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    rows = await db.scalars(stmt.order_by(Notification.created_at.desc()).limit(limit))
    return [NotificationOut.model_validate(n) for n in rows.all()]


@router.get("/notifications/unread-count", summary="Unread badge counts")
async def unread_count(principal: CurrentPrincipal, db: DB) -> dict[str, int]:
    notifications = await db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == principal.user.id, Notification.read_at.is_(None))
    )
    return {
        "notifications": notifications or 0,
        "messages": await _unread_total(db, principal.user.id),
    }


@router.post("/notifications/read", status_code=204, summary="Mark notifications read")
async def mark_notifications_read(data: MarkRead, principal: CurrentPrincipal, db: DB) -> None:
    cond = and_(Notification.user_id == principal.user.id, Notification.read_at.is_(None))
    if data.ids:
        cond = and_(cond, Notification.id.in_(data.ids))
    await db.execute(update(Notification).where(cond).values(read_at=utcnow()))
    await db.commit()


unread_messages_total = _unread_total
