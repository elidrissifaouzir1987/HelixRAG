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
from helixrag_core.models.collection import Collection


@dataclass(frozen=True)
class ConversationView:
    conversation: Conversation
    message_count: int
    scope_stale: bool = False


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


async def scope_is_stale(
    session: AsyncSession, conversation: Conversation
) -> bool:
    """Vrai si le scope référence au moins une collection supprimée (T020).

    Les ids morts sont naturellement ignorés par `retrieve()` (intersection avec les
    collections visibles / existence des chunks), mais on le SIGNALE à l'UI pour que
    l'utilisateur sache que son périmètre a rétréci."""
    ids = conversation.scope_collection_ids
    if not ids:
        return False
    existing = set(
        await session.scalars(
            select(Collection.id).where(
                Collection.id.in_([uuid.UUID(x) for x in ids])
            )
        )
    )
    return any(uuid.UUID(x) not in existing for x in ids)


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
    conversations = rows.all()

    # Détection du scope obsolète en UN seul aller-retour : quels ids référencés
    # existent encore parmi toutes les collections citées par ces conversations.
    referenced: set[uuid.UUID] = set()
    for c, _ in conversations:
        referenced.update(uuid.UUID(x) for x in c.scope_collection_ids)
    alive: set[uuid.UUID] = set()
    if referenced:
        alive = set(
            await session.scalars(
                select(Collection.id).where(Collection.id.in_(referenced))
            )
        )

    def _stale(c: Conversation) -> bool:
        return any(uuid.UUID(x) not in alive for x in c.scope_collection_ids)

    return [
        ConversationView(conversation=c, message_count=int(n), scope_stale=_stale(c))
        for c, n in conversations
    ]


async def patch_conversation(
    session: AsyncSession,
    conversation: Conversation,
    *,
    title: str | None,
    model_id: str | None,
    scope_collection_ids: list[uuid.UUID] | None,
    web_enabled: bool | None = None,
) -> Conversation:
    if title is not None:
        conversation.title = title
    if model_id is not None:
        conversation.model_id = model_id
    if scope_collection_ids is not None:
        conversation.scope_collection_ids = [str(c) for c in scope_collection_ids]
    if web_enabled is not None:
        conversation.web_enabled = web_enabled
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
    session: AsyncSession,
    conversation_id: uuid.UUID,
    *,
    include_superseded: bool = False,
) -> list[tuple[Message, list[Citation]]]:
    """Messages de la conversation avec citations (ordre par rang).

    Par défaut, les messages supersédés (branche perdante d'un duel, ancienne
    régénération) sont EXCLUS : ils restent en base mais ne s'affichent pas dans le
    fil. Ils restent accessibles avec `include_superseded=True` (admin/debug)."""
    query = select(Message).where(Message.conversation_id == conversation_id)
    if not include_superseded:
        query = query.where(Message.superseded_by.is_(None))
    messages = list(await session.scalars(query.order_by(Message.position)))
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


async def choose_duel_branch(
    session: AsyncSession, conversation: Conversation, chosen_message_id: uuid.UUID
) -> None:
    """Retient une branche de duel (T024) : l'autre message du groupe est marqué
    supersédé PAR le choisi, et la conversation bascule sur le modèle du choisi.

    `NotFoundError` si le message n'appartient pas à la conversation ou n'a pas de
    `duel_group` (jamais 403 — cohérent avec l'isolation propriétaire)."""
    chosen = await session.scalar(
        select(Message).where(
            Message.id == chosen_message_id,
            Message.conversation_id == conversation.id,
        )
    )
    if chosen is None or chosen.duel_group is None:
        raise NotFoundError()

    others = list(
        await session.scalars(
            select(Message).where(
                Message.duel_group == chosen.duel_group,
                Message.id != chosen.id,
            )
        )
    )
    for other in others:
        other.superseded_by = chosen.id
    # La branche retenue n'est plus supersédée (idempotent : re-choisir la rétablit).
    chosen.superseded_by = None
    if chosen.model_id is not None:
        conversation.model_id = chosen.model_id
