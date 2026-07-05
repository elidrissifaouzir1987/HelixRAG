from __future__ import annotations

import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_api.main import create_app
from helixrag_core.config import Settings
from helixrag_core.ml.client import FakeMLClient

ADMIN_EMAIL = "admin@test.dev"
ADMIN_PASSWORD = "admin-password-123"
USER_PASSWORD = "password-1234"

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isole les tests de tout .env / variable HELIXRAG_* de la machine."""
    for key in list(os.environ):
        if key.startswith("HELIXRAG_"):
            monkeypatch.delenv(key)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    from cryptography.fernet import Fernet

    return Settings(
        _env_file=None,
        env="test",
        # Base FICHIER temporaire : la mémoire partagée (StaticPool) souffre d'une
        # course flush/commit inter-connexions sous pytest-asyncio (diagnostic US4).
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'test.sqlite3').as_posix()}",
        jwt_secret="test-secret-key-of-sufficient-length-42",
        admin_email=ADMIN_EMAIL,
        admin_password=ADMIN_PASSWORD,
        cookie_secure=False,
        blob_dir=str(tmp_path / "blobs"),
        fernet_key=Fernet.generate_key().decode("utf-8"),
    )


@pytest_asyncio.fixture
async def app(settings: Settings) -> AsyncIterator[FastAPI]:
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        yield application


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as http_client:
        yield http_client


@pytest_asyncio.fixture
async def session(app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.session_factory() as db_session:
        yield db_session


@pytest.fixture
def fake_ml(app: FastAPI) -> FakeMLClient:
    """Installe un FakeMLClient (rejouant les IR de fixtures) sur app.state.

    Doit être demandée AVANT de lancer un upload : le handler d'ingestion lit
    app.state.ml_client au moment de l'exécution du job.
    """
    fake = FakeMLClient(ir_fixtures_dir=FIXTURES_DIR)
    app.state.ml_client = fake
    return fake


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def login_token(
    client: AsyncClient, email: str = ADMIN_EMAIL, password: str | None = None
) -> str:
    if password is None:
        password = ADMIN_PASSWORD if email == ADMIN_EMAIL else USER_PASSWORD
    response = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return str(response.json()["access_token"])


async def create_user_api(
    client: AsyncClient,
    admin_token: str,
    *,
    email: str,
    role: str = "member",
    password: str = USER_PASSWORD,
) -> dict[str, object]:
    response = await client.post(
        "/api/v1/users",
        json={"email": email, "password": password, "role": role},
        headers=bearer(admin_token),
    )
    assert response.status_code == 201, response.text
    data: dict[str, object] = response.json()
    return data
