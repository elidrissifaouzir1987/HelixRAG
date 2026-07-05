from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from helixrag_api.deps import AdminDep, CurrentUserDep, SessionDep
from helixrag_api.schemas import (
    CollectionIn,
    CollectionOut,
    CollectionPatchIn,
    MemberOut,
    MemberPutIn,
    UserOut,
)
from helixrag_core.services import collection_service

router = APIRouter(prefix="/collections", tags=["collections"])


def _to_out(info: collection_service.CollectionInfo) -> CollectionOut:
    return CollectionOut(
        id=info.collection.id,
        name=info.collection.name,
        description=info.collection.description,
        member_count=info.member_count,
        created_at=info.collection.created_at,
    )


@router.get("")
async def list_collections(session: SessionDep, user: CurrentUserDep) -> list[CollectionOut]:
    return [_to_out(info) for info in await collection_service.list_collections(session, user)]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_collection(
    body: CollectionIn, session: SessionDep, admin: AdminDep
) -> CollectionOut:
    collection = await collection_service.create_collection(
        session, actor_id=admin.id, name=body.name, description=body.description
    )
    return CollectionOut(
        id=collection.id,
        name=collection.name,
        description=collection.description,
        member_count=0,
        created_at=collection.created_at,
    )


@router.patch("/{collection_id}")
async def patch_collection(
    collection_id: uuid.UUID, body: CollectionPatchIn, session: SessionDep, admin: AdminDep
) -> CollectionOut:
    collection = await collection_service.update_collection(
        session,
        actor_id=admin.id,
        collection_id=collection_id,
        name=body.name,
        description=body.description,
    )
    members = await collection_service.list_members(session, collection_id)
    return CollectionOut(
        id=collection.id,
        name=collection.name,
        description=collection.description,
        member_count=len(members),
        created_at=collection.created_at,
    )


@router.delete("/{collection_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_collection(collection_id: uuid.UUID, session: SessionDep, admin: AdminDep) -> None:
    await collection_service.delete_collection(
        session, actor_id=admin.id, collection_id=collection_id
    )


@router.get("/{collection_id}/members")
async def list_members(
    collection_id: uuid.UUID, session: SessionDep, user: CurrentUserDep
) -> list[MemberOut]:
    # Vérifie la visibilité (404 si non membre et non admin) avant de lister.
    await collection_service.get_visible_collection(session, user, collection_id)
    members = await collection_service.list_members(session, collection_id)
    return [
        MemberOut(user=UserOut.model_validate(u), collection_role=role) for u, role in members
    ]


@router.put("/{collection_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def put_member(
    collection_id: uuid.UUID,
    user_id: uuid.UUID,
    body: MemberPutIn,
    session: SessionDep,
    admin: AdminDep,
) -> None:
    await collection_service.upsert_member(
        session,
        actor_id=admin.id,
        collection_id=collection_id,
        user_id=user_id,
        collection_role=body.collection_role,
    )


@router.delete("/{collection_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_member(
    collection_id: uuid.UUID, user_id: uuid.UUID, session: SessionDep, admin: AdminDep
) -> None:
    await collection_service.remove_member(
        session, actor_id=admin.id, collection_id=collection_id, user_id=user_id
    )
