import pytest
from conftest import ADMIN_EMAIL, ADMIN_PASSWORD
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.config import Settings
from helixrag_core.errors import InvalidCredentialsError, InvalidTokenError
from helixrag_core.models import AuditLog, RefreshSession, User, UserRole
from helixrag_core.services import auth_service


async def test_login_success_returns_tokens_and_audit(
    session: AsyncSession, settings: Settings
) -> None:
    pair = await auth_service.login(
        session, settings, email=ADMIN_EMAIL, password=ADMIN_PASSWORD
    )
    await session.commit()

    assert pair.access_token
    assert pair.refresh_token
    assert pair.user.email == ADMIN_EMAIL
    audit = await session.scalar(select(AuditLog).where(AuditLog.action == "auth.login"))
    assert audit is not None and audit.actor_id == pair.user.id


async def test_login_normalizes_email(session: AsyncSession, settings: Settings) -> None:
    pair = await auth_service.login(
        session, settings, email=f"  {ADMIN_EMAIL.upper()}  ", password=ADMIN_PASSWORD
    )
    assert pair.user.email == ADMIN_EMAIL


async def test_login_wrong_password_generic_error_and_audit(
    session: AsyncSession, settings: Settings
) -> None:
    with pytest.raises(InvalidCredentialsError):
        await auth_service.login(session, settings, email=ADMIN_EMAIL, password="wrong-password")
    failed = await session.scalar(
        select(AuditLog).where(AuditLog.action == "auth.login_failed")
    )
    assert failed is not None  # commité malgré l'exception (traçabilité FR-013)


async def test_login_unknown_email_same_error(session: AsyncSession, settings: Settings) -> None:
    with pytest.raises(InvalidCredentialsError):
        await auth_service.login(
            session, settings, email="ghost@test.dev", password="whatever-123"
        )


async def test_login_inactive_user_rejected(session: AsyncSession, settings: Settings) -> None:
    user = await session.scalar(select(User).where(User.email == ADMIN_EMAIL))
    assert user is not None
    user.is_active = False
    await session.commit()
    with pytest.raises(InvalidCredentialsError):
        await auth_service.login(session, settings, email=ADMIN_EMAIL, password=ADMIN_PASSWORD)


async def test_refresh_rotates_and_detects_reuse(
    session: AsyncSession, settings: Settings
) -> None:
    pair = await auth_service.login(
        session, settings, email=ADMIN_EMAIL, password=ADMIN_PASSWORD
    )
    await session.commit()

    rotated = await auth_service.refresh(session, settings, refresh_token=pair.refresh_token)
    await session.commit()
    assert rotated.refresh_token != pair.refresh_token

    # Réutilisation de l'ancien token → toute la famille est révoquée.
    with pytest.raises(InvalidTokenError):
        await auth_service.refresh(session, settings, refresh_token=pair.refresh_token)
    with pytest.raises(InvalidTokenError):
        await auth_service.refresh(session, settings, refresh_token=rotated.refresh_token)
    reuse_audit = await session.scalar(
        select(AuditLog).where(AuditLog.action == "auth.refresh_reuse")
    )
    assert reuse_audit is not None


async def test_logout_revokes_session(session: AsyncSession, settings: Settings) -> None:
    pair = await auth_service.login(
        session, settings, email=ADMIN_EMAIL, password=ADMIN_PASSWORD
    )
    await session.commit()
    await auth_service.logout(session, refresh_token=pair.refresh_token)
    await session.commit()
    with pytest.raises(InvalidTokenError):
        await auth_service.refresh(session, settings, refresh_token=pair.refresh_token)


async def test_bootstrap_admin_idempotent(session: AsyncSession, settings: Settings) -> None:
    before = await session.scalar(select(User).where(User.email == ADMIN_EMAIL))
    assert before is not None
    original_hash = before.password_hash

    await auth_service.bootstrap_admin(session, settings)  # déjà exécuté par le lifespan
    await session.commit()

    admins = await session.scalar(
        select(func.count()).select_from(User).where(User.role == UserRole.ADMIN)
    )
    assert admins == 1
    after = await session.scalar(select(User).where(User.email == ADMIN_EMAIL))
    assert after is not None and after.password_hash == original_hash


async def test_refresh_unknown_token_rejected(session: AsyncSession, settings: Settings) -> None:
    with pytest.raises(InvalidTokenError):
        await auth_service.refresh(session, settings, refresh_token="jamais-emis")
    count = await session.scalar(select(func.count()).select_from(RefreshSession))
    assert count == 0
