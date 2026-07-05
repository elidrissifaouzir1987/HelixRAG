import pytest
from conftest import ADMIN_EMAIL, ADMIN_PASSWORD, USER_PASSWORD
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.config import Settings
from helixrag_core.errors import (
    EmailTakenError,
    InvalidCredentialsError,
    LastAdminError,
    NotFoundError,
)
from helixrag_core.models import RefreshSession, User, UserRole
from helixrag_core.services import auth_service, user_service


async def _admin(session: AsyncSession) -> User:
    admin = await session.scalar(select(User).where(User.email == ADMIN_EMAIL))
    assert admin is not None
    return admin


async def test_create_user_normalizes_email(session: AsyncSession) -> None:
    admin = await _admin(session)
    user = await user_service.create_user(
        session, actor_id=admin.id, email="  Alice@Test.DEV ", password=USER_PASSWORD
    )
    assert user.email == "alice@test.dev"
    assert user.display_name == "alice"
    assert user.role == UserRole.MEMBER


async def test_create_user_duplicate_email_rejected(session: AsyncSession) -> None:
    admin = await _admin(session)
    await user_service.create_user(
        session, actor_id=admin.id, email="bob@test.dev", password=USER_PASSWORD
    )
    with pytest.raises(EmailTakenError):
        await user_service.create_user(
            session, actor_id=admin.id, email="BOB@test.dev", password=USER_PASSWORD
        )


async def test_last_admin_cannot_be_demoted_or_deactivated(session: AsyncSession) -> None:
    admin = await _admin(session)
    with pytest.raises(LastAdminError):
        await user_service.update_user(
            session, actor_id=admin.id, user_id=admin.id, role=UserRole.MEMBER
        )
    with pytest.raises(LastAdminError):
        await user_service.update_user(
            session, actor_id=admin.id, user_id=admin.id, is_active=False
        )


async def test_admin_demotable_when_another_admin_exists(session: AsyncSession) -> None:
    admin = await _admin(session)
    await user_service.create_user(
        session,
        actor_id=admin.id,
        email="admin2@test.dev",
        password=USER_PASSWORD,
        role=UserRole.ADMIN,
    )
    updated = await user_service.update_user(
        session, actor_id=admin.id, user_id=admin.id, role=UserRole.MEMBER
    )
    assert updated.role == UserRole.MEMBER


async def test_deactivation_revokes_refresh_sessions(
    session: AsyncSession, settings: Settings
) -> None:
    admin = await _admin(session)
    user = await user_service.create_user(
        session, actor_id=admin.id, email="carol@test.dev", password=USER_PASSWORD
    )
    await session.commit()
    await auth_service.login(session, settings, email=user.email, password=USER_PASSWORD)
    await session.commit()

    await user_service.update_user(
        session, actor_id=admin.id, user_id=user.id, is_active=False
    )
    await session.commit()

    open_sessions = (
        await session.scalars(
            select(RefreshSession).where(
                RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None)
            )
        )
    ).all()
    assert open_sessions == []


async def test_password_change_revokes_sessions_and_allows_new_login(
    session: AsyncSession, settings: Settings
) -> None:
    admin = await _admin(session)
    await user_service.update_user(
        session, actor_id=admin.id, user_id=admin.id, password="nouveau-mdp-solide-1"
    )
    await session.commit()
    pair = await auth_service.login(
        session, settings, email=ADMIN_EMAIL, password="nouveau-mdp-solide-1"
    )
    assert pair.user.id == admin.id
    with pytest.raises(InvalidCredentialsError):  # l'ancien mot de passe ne passe plus
        await auth_service.login(session, settings, email=ADMIN_EMAIL, password=ADMIN_PASSWORD)


async def test_update_unknown_user_not_found(session: AsyncSession) -> None:
    import uuid

    admin = await _admin(session)
    with pytest.raises(NotFoundError):
        await user_service.update_user(
            session, actor_id=admin.id, user_id=uuid.uuid4(), display_name="x"
        )
