"""Collections : la visibilité est filtrée DANS les requêtes (constitution VI),
jamais en post-traitement. Un non-membre reçoit `not_found` (pas `forbidden`)
pour ne pas révéler l'existence d'une collection.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import Select, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.errors import NameTakenError, NotFoundError
from helixrag_core.models import Collection, CollectionMember, CollectionRole, User, UserRole
from helixrag_core.services.audit_service import record_audit


@dataclass(frozen=True)
class CollectionInfo:
    collection: Collection
    member_count: int


def _visible_query(user: User) -> Select[tuple[Collection]]:
    query = select(Collection)
    if user.role != UserRole.ADMIN:
        query = query.join(
            CollectionMember, CollectionMember.collection_id == Collection.id
        ).where(CollectionMember.user_id == user.id)
    return query


async def list_collections(session: AsyncSession, user: User) -> list[CollectionInfo]:
    counts = (
        select(
            CollectionMember.collection_id,
            func.count(CollectionMember.user_id).label("member_count"),
        )
        .group_by(CollectionMember.collection_id)
        .subquery()
    )
    query = (
        _visible_query(user)
        .add_columns(func.coalesce(counts.c.member_count, 0))
        .outerjoin(counts, counts.c.collection_id == Collection.id)
        .order_by(Collection.name)
    )
    rows = await session.execute(query)
    return [CollectionInfo(collection=c, member_count=int(n)) for c, n in rows.all()]


async def get_visible_collection(
    session: AsyncSession, user: User, collection_id: uuid.UUID
) -> Collection:
    collection = await session.scalar(_visible_query(user).where(Collection.id == collection_id))
    if collection is None:
        raise NotFoundError()
    return collection


async def create_collection(
    session: AsyncSession, *, actor_id: uuid.UUID, name: str, description: str | None = None
) -> Collection:
    name = name.strip()
    existing = await session.scalar(select(Collection.id).where(Collection.name == name))
    if existing is not None:
        raise NameTakenError()
    collection = Collection(name=name, description=description)
    session.add(collection)
    await session.flush()
    await record_audit(
        session,
        action="collection.create",
        actor_id=actor_id,
        target_type="collection",
        target_id=collection.id,
        detail={"name": name},
    )
    return collection


async def update_collection(
    session: AsyncSession,
    *,
    actor_id: uuid.UUID,
    collection_id: uuid.UUID,
    name: str | None = None,
    description: str | None = None,
) -> Collection:
    collection = await session.get(Collection, collection_id)
    if collection is None:
        raise NotFoundError()
    if name is not None and name.strip() != collection.name:
        name = name.strip()
        existing = await session.scalar(select(Collection.id).where(Collection.name == name))
        if existing is not None:
            raise NameTakenError()
        collection.name = name
    if description is not None:
        collection.description = description
    await record_audit(
        session,
        action="collection.update",
        actor_id=actor_id,
        target_type="collection",
        target_id=collection.id,
        detail={"name": collection.name},
    )
    return collection


async def delete_collection(
    session: AsyncSession, *, actor_id: uuid.UUID, collection_id: uuid.UUID
) -> None:
    collection = await session.get(Collection, collection_id)
    if collection is None:
        raise NotFoundError()
    await session.execute(
        delete(CollectionMember).where(CollectionMember.collection_id == collection_id)
    )
    await session.delete(collection)
    await record_audit(
        session,
        action="collection.delete",
        actor_id=actor_id,
        target_type="collection",
        target_id=collection_id,
        detail={"name": collection.name},
    )


async def list_members(
    session: AsyncSession, collection_id: uuid.UUID
) -> list[tuple[User, CollectionRole]]:
    rows = await session.execute(
        select(User, CollectionMember.collection_role)
        .join(CollectionMember, CollectionMember.user_id == User.id)
        .where(CollectionMember.collection_id == collection_id)
        .order_by(User.email)
    )
    return [(user, role) for user, role in rows.all()]


async def upsert_member(
    session: AsyncSession,
    *,
    actor_id: uuid.UUID,
    collection_id: uuid.UUID,
    user_id: uuid.UUID,
    collection_role: CollectionRole = CollectionRole.READER,
) -> None:
    if await session.get(Collection, collection_id) is None:
        raise NotFoundError()
    if await session.get(User, user_id) is None:
        raise NotFoundError()
    member = await session.get(CollectionMember, (collection_id, user_id))
    if member is None:
        session.add(
            CollectionMember(
                collection_id=collection_id, user_id=user_id, collection_role=collection_role
            )
        )
    else:
        member.collection_role = collection_role
    await record_audit(
        session,
        action="collection.member_add",
        actor_id=actor_id,
        target_type="collection",
        target_id=collection_id,
        detail={"user_id": str(user_id), "collection_role": collection_role.value},
    )


async def remove_member(
    session: AsyncSession,
    *,
    actor_id: uuid.UUID,
    collection_id: uuid.UUID,
    user_id: uuid.UUID,
) -> None:
    member = await session.get(CollectionMember, (collection_id, user_id))
    if member is None:
        raise NotFoundError()
    await session.delete(member)
    await record_audit(
        session,
        action="collection.member_remove",
        actor_id=actor_id,
        target_type="collection",
        target_id=collection_id,
        detail={"user_id": str(user_id)},
    )
