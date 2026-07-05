from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.config import Settings
from helixrag_core.errors import ForbiddenError, InvalidTokenError
from helixrag_core.models import User, UserRole
from helixrag_core.security import decode_access_token


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    factory = request.app.state.session_factory
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


async def get_current_user(
    request: Request, session: SessionDep, settings: SettingsDep
) -> User:
    authorization = request.headers.get("Authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise InvalidTokenError()
    claims = decode_access_token(secret=settings.jwt_secret.get_secret_value(), token=token)
    user = await session.get(User, claims.user_id)
    if user is None or not user.is_active:
        raise InvalidTokenError()
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


def require_role(*roles: UserRole) -> Callable[..., Coroutine[Any, Any, User]]:
    async def _guard(user: CurrentUserDep) -> User:
        if user.role not in roles:
            raise ForbiddenError()
        return user

    return _guard


AdminDep = Annotated[User, Depends(require_role(UserRole.ADMIN))]
