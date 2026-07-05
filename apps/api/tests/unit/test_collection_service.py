"""SC-003 : un utilisateur hors d'une collection n'y accède par AUCUN chemin.
Ces tests échouent si le filtrage par appartenance disparaît (constitution VI).
"""

import pytest
from conftest import ADMIN_EMAIL, USER_PASSWORD
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.errors import NameTakenError, NotFoundError
from helixrag_core.models import User
from helixrag_core.services import collection_service, user_service


async def _admin(session: AsyncSession) -> User:
    admin = await session.scalar(select(User).where(User.email == ADMIN_EMAIL))
    assert admin is not None
    return admin


async def _member(session: AsyncSession, email: str = "membre@test.dev") -> User:
    admin = await _admin(session)
    return await user_service.create_user(
        session, actor_id=admin.id, email=email, password=USER_PASSWORD
    )


async def test_member_outside_collection_sees_nothing(session: AsyncSession) -> None:
    admin = await _admin(session)
    member = await _member(session)
    secret = await collection_service.create_collection(
        session, actor_id=admin.id, name="Confidentiel"
    )

    visible = await collection_service.list_collections(session, member)
    assert visible == []

    with pytest.raises(NotFoundError):  # 404, pas 403 : ne révèle pas l'existence
        await collection_service.get_visible_collection(session, member, secret.id)


async def test_membership_grants_visibility(session: AsyncSession) -> None:
    admin = await _admin(session)
    member = await _member(session)
    collection = await collection_service.create_collection(
        session, actor_id=admin.id, name="Projet A"
    )
    await collection_service.upsert_member(
        session, actor_id=admin.id, collection_id=collection.id, user_id=member.id
    )

    visible = await collection_service.list_collections(session, member)
    assert [info.collection.id for info in visible] == [collection.id]
    assert visible[0].member_count == 1

    found = await collection_service.get_visible_collection(session, member, collection.id)
    assert found.id == collection.id


async def test_admin_sees_all_collections(session: AsyncSession) -> None:
    admin = await _admin(session)
    await collection_service.create_collection(session, actor_id=admin.id, name="Alpha")
    await collection_service.create_collection(session, actor_id=admin.id, name="Beta")
    visible = await collection_service.list_collections(session, admin)
    assert [info.collection.name for info in visible] == ["Alpha", "Beta"]


async def test_duplicate_name_rejected(session: AsyncSession) -> None:
    admin = await _admin(session)
    await collection_service.create_collection(session, actor_id=admin.id, name="Unique")
    with pytest.raises(NameTakenError):
        await collection_service.create_collection(session, actor_id=admin.id, name="Unique")


async def test_remove_member_revokes_visibility(session: AsyncSession) -> None:
    admin = await _admin(session)
    member = await _member(session)
    collection = await collection_service.create_collection(
        session, actor_id=admin.id, name="Temporaire"
    )
    await collection_service.upsert_member(
        session, actor_id=admin.id, collection_id=collection.id, user_id=member.id
    )
    await collection_service.remove_member(
        session, actor_id=admin.id, collection_id=collection.id, user_id=member.id
    )
    assert await collection_service.list_collections(session, member) == []


async def test_delete_collection_cascades_members(session: AsyncSession) -> None:
    admin = await _admin(session)
    member = await _member(session)
    collection = await collection_service.create_collection(
        session, actor_id=admin.id, name="Éphémère"
    )
    await collection_service.upsert_member(
        session, actor_id=admin.id, collection_id=collection.id, user_id=member.id
    )
    await collection_service.delete_collection(
        session, actor_id=admin.id, collection_id=collection.id
    )
    assert await collection_service.list_collections(session, admin) == []
