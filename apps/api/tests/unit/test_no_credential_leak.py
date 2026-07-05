"""FR-003 (2e clause) : aucune donnée d'identification en clair dans l'audit
ni dans les réponses API. Constitution I."""

import json

import pytest
from conftest import ADMIN_EMAIL, ADMIN_PASSWORD
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.config import Settings
from helixrag_core.errors import InvalidCredentialsError
from helixrag_core.models import AuditLog, RefreshSession
from helixrag_core.services import auth_service

SECRET_MARKERS = (ADMIN_PASSWORD, "mot-de-passe-secret-999")


async def test_audit_never_contains_passwords_or_tokens(
    session: AsyncSession, settings: Settings
) -> None:
    pair = await auth_service.login(
        session, settings, email=ADMIN_EMAIL, password=ADMIN_PASSWORD
    )
    await session.commit()
    with pytest.raises(InvalidCredentialsError):
        await auth_service.login(
            session, settings, email=ADMIN_EMAIL, password="mot-de-passe-secret-999"
        )

    rows = (await session.scalars(select(AuditLog))).all()
    assert rows, "l'audit doit contenir des entrées"
    dump = json.dumps([(r.action, r.detail) for r in rows])
    for secret in (*SECRET_MARKERS, pair.refresh_token, pair.access_token):
        assert secret not in dump


async def test_refresh_token_stored_only_hashed(
    session: AsyncSession, settings: Settings
) -> None:
    pair = await auth_service.login(
        session, settings, email=ADMIN_EMAIL, password=ADMIN_PASSWORD
    )
    await session.commit()
    stored = (await session.scalars(select(RefreshSession.token_hash))).all()
    assert stored and pair.refresh_token not in stored


async def test_api_responses_never_expose_hashes(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    body = response.text
    assert "password_hash" not in body
    assert "$argon2" not in body
