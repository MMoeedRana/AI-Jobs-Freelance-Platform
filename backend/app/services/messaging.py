from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.models import Conversation, ConversationParticipant, OrgRole, User
from app.services.access import membership


async def open_conversation(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    subject: str,
    participants: Iterable[uuid.UUID | None],
    application_id: uuid.UUID | None = None,
    proposal_id: uuid.UUID | None = None,
) -> Conversation:
    conv = Conversation(
        organization_id=organization_id,
        subject=subject[:200],
        application_id=application_id,
        proposal_id=proposal_id,
    )
    db.add(conv)
    await db.flush()
    for uid in {p for p in participants if p}:
        db.add(ConversationParticipant(conversation_id=conv.id, user_id=uid))
    return conv


async def ensure_participant(
    db: AsyncSession, conv_id: uuid.UUID, user_id: uuid.UUID
) -> ConversationParticipant:
    part = await db.get(ConversationParticipant, (conv_id, user_id))
    if part is None:
        part = ConversationParticipant(conversation_id=conv_id, user_id=user_id)
        db.add(part)
        await db.flush()
    return part


async def conversation_access(
    db: AsyncSession, user: User, conv_id: uuid.UUID
) -> tuple[Conversation, bool]:
    """Returns (conversation, can_send). Participants and the owning org's members may read;
    analysts are read-only. Everyone else gets 404."""
    conv = await db.get(Conversation, conv_id)
    if conv is None:
        raise NotFound("Conversation not found.")
    if await db.get(ConversationParticipant, (conv.id, user.id)):
        member = await membership(db, user.id, conv.organization_id)
        return conv, member is None or member.role != OrgRole.ANALYST
    member = await membership(db, user.id, conv.organization_id)
    if member is None:
        raise NotFound("Conversation not found.")
    return conv, member.role != OrgRole.ANALYST


async def conversation_id_for(
    db: AsyncSession,
    *,
    application_id: uuid.UUID | None = None,
    proposal_id: uuid.UUID | None = None,
) -> uuid.UUID | None:
    if application_id:
        return await db.scalar(
            select(Conversation.id).where(Conversation.application_id == application_id)
        )
    if proposal_id:
        return await db.scalar(
            select(Conversation.id).where(Conversation.proposal_id == proposal_id)
        )
    return None
