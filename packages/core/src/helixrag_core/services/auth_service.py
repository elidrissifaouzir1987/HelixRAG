"""Authentification : login, rotation de refresh, logout, bootstrap admin.

Convention transactionnelle : les services n'appellent `commit()` que pour
persister un audit AVANT de lever une erreur (sinon le rollback global du
gestionnaire de session l'effacerait). Le commit nominal appartient à l'appelant.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.config import Settings
from helixrag_core.db import utcnow
from helixrag_core.errors import InvalidCredentialsError, InvalidTokenError
from helixrag_core.models import RefreshSession, User, UserRole
from helixrag_core.security import (
    DUMMY_HASH,
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from helixrag_core.services.audit_service import record_audit


def normalize_email(email: str) -> str:
    return email.strip().lower()


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str
    user: User


async def bootstrap_admin(session: AsyncSession, settings: Settings) -> None:
    """Crée l'admin initial si aucun admin actif n'existe. Idempotent (FR-001)."""
    existing = await session.scalar(
        select(User.id).where(User.role == UserRole.ADMIN, User.is_active).limit(1)
    )
    if existing is not None:
        return
    email = normalize_email(settings.admin_email)
    user = User(
        email=email,
        password_hash=hash_password(settings.admin_password.get_secret_value()),
        display_name=email.split("@")[0],
        role=UserRole.ADMIN,
    )
    session.add(user)
    await session.flush()
    await record_audit(
        session,
        action="user.create",
        target_type="user",
        target_id=user.id,
        detail={"bootstrap": True, "email": email},
    )


def _issue_access(settings: Settings, user: User) -> str:
    return create_access_token(
        secret=settings.jwt_secret.get_secret_value(),
        user_id=user.id,
        role=user.role.value,
        ttl_minutes=settings.access_token_ttl_minutes,
    )


async def _open_refresh_session(
    session: AsyncSession, settings: Settings, user: User, family_id: uuid.UUID
) -> str:
    token = generate_refresh_token()
    session.add(
        RefreshSession(
            user_id=user.id,
            token_hash=hash_refresh_token(token),
            family_id=family_id,
            expires_at=utcnow() + timedelta(days=settings.refresh_token_ttl_days),
        )
    )
    return token


async def login(
    session: AsyncSession, settings: Settings, *, email: str, password: str
) -> TokenPair:
    email = normalize_email(email)
    user = await session.scalar(select(User).where(User.email == email))
    if user is None:
        verify_password(DUMMY_HASH, password)  # uniformise le temps de réponse
        await record_audit(session, action="auth.login_failed", detail={"email": email})
        await session.commit()
        raise InvalidCredentialsError()
    if not user.is_active or not verify_password(user.password_hash, password):
        await record_audit(
            session, action="auth.login_failed", actor_id=user.id, detail={"email": email}
        )
        await session.commit()
        raise InvalidCredentialsError()

    refresh = await _open_refresh_session(session, settings, user, family_id=uuid.uuid4())
    await record_audit(session, action="auth.login", actor_id=user.id)
    return TokenPair(access_token=_issue_access(settings, user), refresh_token=refresh, user=user)


async def refresh(session: AsyncSession, settings: Settings, *, refresh_token: str) -> TokenPair:
    row = await session.scalar(
        select(RefreshSession).where(RefreshSession.token_hash == hash_refresh_token(refresh_token))
    )
    if row is None:
        raise InvalidTokenError()

    if row.revoked_at is not None:
        # Réutilisation d'un token déjà tourné : compromission probable → toute la famille tombe.
        await session.execute(
            update(RefreshSession)
            .where(RefreshSession.family_id == row.family_id, RefreshSession.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
        await record_audit(session, action="auth.refresh_reuse", actor_id=row.user_id)
        await session.commit()
        raise InvalidTokenError()

    if row.expires_at <= utcnow():
        raise InvalidTokenError()

    user = await session.get(User, row.user_id)
    if user is None or not user.is_active:
        row.revoked_at = utcnow()
        await session.commit()
        raise InvalidTokenError()

    row.revoked_at = utcnow()
    new_refresh = await _open_refresh_session(session, settings, user, family_id=row.family_id)
    return TokenPair(
        access_token=_issue_access(settings, user), refresh_token=new_refresh, user=user
    )


async def logout(session: AsyncSession, *, refresh_token: str) -> None:
    row = await session.scalar(
        select(RefreshSession).where(RefreshSession.token_hash == hash_refresh_token(refresh_token))
    )
    if row is not None and row.revoked_at is None:
        row.revoked_at = utcnow()


async def revoke_all_for_user(session: AsyncSession, user_id: uuid.UUID) -> None:
    await session.execute(
        update(RefreshSession)
        .where(RefreshSession.user_id == user_id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
