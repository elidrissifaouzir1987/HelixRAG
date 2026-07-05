"""Service conversations (CRUD scopé propriétaire) + hydratation des messages.

Une conversation n'est visible QUE de son propriétaire : un accès par un autre
utilisateur lève `NotFoundError` (404, jamais 403 — ne révèle pas l'existence,
SC-005 étendu aux conversations). Les messages sont retournés avec leurs citations
résolues (ordre par rang).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.errors import NotFoundError
from helixrag_core.models import User
from helixrag_core.models.chat import (
    AnswerTrace,
    Citation,
    Conversation,
    ConversationStatus,
    Message,
)


@dataclass(frozen=True)
class ConversationView:
    conversation: Conversation
    message_count: int


async def create_conversation(
    session: AsyncSession,
    user: User,
    *,
    model_id: str,
    scope_collection_ids: list[uuid.UUID],
) -> Conversation:
    conversation = Conversation(
        owner_id=user.id,
        model_id=model_id,
        scope_collection_ids=[str(c) for c in scope_collection_ids],
        status=ConversationStatus.ACTIVE,
    )
    session.add(conversation)
    await session.flush()
    return conversation


async def get_owned_conversation(
    session: AsyncSession, user: User, conversation_id: uuid.UUID
) -> Conversation:
    conversation = await session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.owner_id == user.id,
        )
    )
    if conversation is None:
        raise NotFoundError()
    return conversation


async def list_conversations(
    session: AsyncSession, user: User
) -> list[ConversationView]:
    count_sq = (
        select(Message.conversation_id, func.count(Message.id).label("cnt"))
        .group_by(Message.conversation_id)
        .subquery()
    )
    rows = await session.execute(
        select(Conversation, func.coalesce(count_sq.c.cnt, 0))
        .outerjoin(count_sq, count_sq.c.conversation_id == Conversation.id)
        .where(Conversation.owner_id == user.id)
        .order_by(Conversation.updated_at.desc(), Conversation.id)
    )
    return [ConversationView(conversation=c, message_count=int(n)) for c, n in rows.all()]


async def patch_conversation(
    session: AsyncSession,
    conversation: Conversation,
    *,
    title: str | None,
    model_id: str | None,
    scope_collection_ids: list[uuid.UUID] | None,
) -> Conversation:
    if title is not None:
        conversation.title = title
    if model_id is not None:
        conversation.model_id = model_id
    if scope_collection_ids is not None:
        conversation.scope_collection_ids = [str(c) for c in scope_collection_ids]
    return conversation


async def delete_conversation(session: AsyncSession, conversation: Conversation) -> None:
    """Supprime la conversation et TOUS ses enfants (messages/citations/traces).

    Suppression explicite dans l'ordre des dépendances : Postgres appliquerait la
    cascade ON DELETE, mais SQLite (dev/tests) n'active pas les FK par défaut — on ne
    dépend donc pas du backend. Les chunks cités ne sont jamais touchés (RESTRICT ne
    concerne que le chunk, pas la citation qui tombe avec son message)."""
    message_ids = list(
        await session.scalars(
            select(Message.id).where(Message.conversation_id == conversation.id)
        )
    )
    if message_ids:
        await session.execute(delete(Citation).where(Citation.message_id.in_(message_ids)))
        await session.execute(
            delete(AnswerTrace).where(AnswerTrace.message_id.in_(message_ids))
        )
        # Dénoue les auto-références superseded_by avant de supprimer les messages.
        await session.execute(
            delete(Message).where(Message.conversation_id == conversation.id)
        )
    await session.execute(delete(Conversation).where(Conversation.id == conversation.id))


async def list_messages(
    session: AsyncSession, conversation_id: uuid.UUID
) -> list[tuple[Message, list[Citation]]]:
    messages = list(
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.position)
        )
    )
    if not messages:
        return []
    citations = list(
        await session.scalars(
            select(Citation)
            .where(Citation.message_id.in_([m.id for m in messages]))
            .order_by(Citation.rank)
        )
    )
    by_message: dict[uuid.UUID, list[Citation]] = {}
    for c in citations:
        by_message.setdefault(c.message_id, []).append(c)
    return [(m, by_message.get(m.id, [])) for m in messages]


async def last_answer_message(
    session: AsyncSession, conversation_id: uuid.UUID
) -> Message | None:
    """Dernière réponse assistant non supersédée (pour la régénération)."""
    message: Message | None = await session.scalar(
        select(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.role == "assistant",
            Message.superseded_by.is_(None),
        )
        .order_by(Message.position.desc())
        .limit(1)
    )
    return message
