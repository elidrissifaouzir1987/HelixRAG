from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from helixrag_api.deps import AdminDep, SessionDep
from helixrag_api.schemas import UserCreateIn, UserOut, UserPatchIn
from helixrag_core.services import user_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get("")
async def list_users(session: SessionDep, admin: AdminDep) -> list[UserOut]:
    users = await user_service.list_users(session)
    return [UserOut.model_validate(u) for u in users]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_user(body: UserCreateIn, session: SessionDep, admin: AdminDep) -> UserOut:
    user = await user_service.create_user(
        session,
        actor_id=admin.id,
        email=body.email,
        password=body.password,
        display_name=body.display_name,
        role=body.role,
    )
    return UserOut.model_validate(user)


@router.patch("/{user_id}")
async def patch_user(
    user_id: uuid.UUID, body: UserPatchIn, session: SessionDep, admin: AdminDep
) -> UserOut:
    user = await user_service.update_user(
        session,
        actor_id=admin.id,
        user_id=user_id,
        display_name=body.display_name,
        role=body.role,
        is_active=body.is_active,
        password=body.password,
    )
    return UserOut.model_validate(user)
