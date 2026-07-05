from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.errors import EmailTakenError, LastAdminError, NotFoundError
from helixrag_core.models import User, UserRole
from helixrag_core.security import hash_password
from helixrag_core.services.audit_service import record_audit
from helixrag_core.services.auth_service import normalize_email, revoke_all_for_user


async def list_users(session: AsyncSession) -> list[User]:
    result = await session.scalars(select(User).order_by(User.created_at))
    return list(result)


async def create_user(
    session: AsyncSession,
    *,
    actor_id: uuid.UUID,
    email: str,
    password: str,
    display_name: str | None = None,
    role: UserRole = UserRole.MEMBER,
) -> User:
    email = normalize_email(email)
    existing = await session.scalar(select(User.id).where(User.email == email))
    if existing is not None:
        raise EmailTakenError()
    user = User(
        email=email,
        password_hash=hash_password(password),
        display_name=display_name or email.split("@")[0],
        role=role,
    )
    session.add(user)
    await session.flush()
    await record_audit(
        session,
        action="user.create",
        actor_id=actor_id,
        target_type="user",
        target_id=user.id,
        detail={"email": email, "role": role.value},
    )
    return user


async def _count_other_active_admins(session: AsyncSession, user_id: uuid.UUID) -> int:
    count = await session.scalar(
        select(func.count())
        .select_from(User)
        .where(User.role == UserRole.ADMIN, User.is_active, User.id != user_id)
    )
    return int(count or 0)


async def update_user(
    session: AsyncSession,
    *,
    actor_id: uuid.UUID,
    user_id: uuid.UUID,
    display_name: str | None = None,
    role: UserRole | None = None,
    is_active: bool | None = None,
    password: str | None = None,
) -> User:
    user = await session.get(User, user_id)
    if user is None:
        raise NotFoundError()

    losing_admin = user.role == UserRole.ADMIN and user.is_active and (
        (role is not None and role != UserRole.ADMIN) or is_active is False
    )
    if losing_admin and await _count_other_active_admins(session, user_id) == 0:
        raise LastAdminError()

    changes: dict[str, object] = {}
    if display_name is not None:
        user.display_name = display_name
        changes["display_name"] = display_name
    if role is not None and role != user.role:
        user.role = role
        changes["role"] = role.value
    if password is not None:
        user.password_hash = hash_password(password)
        changes["password"] = "changed"
        await revoke_all_for_user(session, user_id)
    if is_active is not None and is_active != user.is_active:
        user.is_active = is_active
        changes["is_active"] = is_active
        if not is_active:
            await revoke_all_for_user(session, user_id)

    action = "user.deactivate" if is_active is False else "user.update"
    await record_audit(
        session,
        action=action,
        actor_id=actor_id,
        target_type="user",
        target_id=user.id,
        detail=changes,
    )
    return user
