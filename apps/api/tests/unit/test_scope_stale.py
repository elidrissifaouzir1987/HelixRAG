"""Scope obsolète (T020) : une collection du scope supprimée → scope_stale signalé.

Les ids morts sont ignorés par retrieve (intersection scope∩permissions) ; on vérifie
ici que le signalement remonte via ConversationOut et l'en-tête des messages.
"""

from __future__ import annotations

import uuid

import pytest
from chat_seed import add_member, make_collection, make_user
from conftest import bearer, login_token
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import delete

from helixrag_core.models.collection import Collection, CollectionMember

pytestmark = pytest.mark.asyncio


async def _seed_two_collections(app: FastAPI, email: str) -> tuple[str, str]:
    async with app.state.session_factory() as session:
        member = await make_user(session, email)
        c1 = await make_collection(session, "Alive")
        c2 = await make_collection(session, "Doomed")
        await add_member(session, c1, member)
        await add_member(session, c2, member)
        await session.commit()
        return str(c1.id), str(c2.id)


async def _delete_collection(app: FastAPI, collection_id: str) -> None:
    async with app.state.session_factory() as session:
        cid = uuid.UUID(collection_id)
        await session.execute(
            delete(CollectionMember).where(CollectionMember.collection_id == cid)
        )
        await session.execute(delete(Collection).where(Collection.id == cid))
        await session.commit()


async def test_scope_stale_when_collection_deleted(
    client: AsyncClient, app: FastAPI
) -> None:
    alive_id, doomed_id = await _seed_two_collections(app, "stale@test.dev")
    token = await login_token(client, "stale@test.dev")

    resp = await client.post(
        "/api/v1/conversations",
        json={"model_id": "qwen2.5:7b", "scope_collection_ids": [alive_id, doomed_id]},
        headers=bearer(token),
    )
    conv_id = resp.json()["id"]

    # Tant que les deux collections existent : scope frais.
    resp = await client.get("/api/v1/conversations", headers=bearer(token))
    conv = next(c for c in resp.json() if c["id"] == conv_id)
    assert conv["scope_stale"] is False

    resp = await client.get(
        f"/api/v1/conversations/{conv_id}/messages", headers=bearer(token)
    )
    assert resp.headers.get("X-Scope-Stale") is None

    # Suppression d'une collection du scope.
    await _delete_collection(app, doomed_id)

    # ConversationOut (liste) porte scope_stale=True.
    resp = await client.get("/api/v1/conversations", headers=bearer(token))
    conv = next(c for c in resp.json() if c["id"] == conv_id)
    assert conv["scope_stale"] is True

    # PATCH renvoie aussi scope_stale.
    resp = await client.patch(
        f"/api/v1/conversations/{conv_id}", json={"title": "x"}, headers=bearer(token)
    )
    assert resp.json()["scope_stale"] is True

    # GET messages signale via l'en-tête.
    resp = await client.get(
        f"/api/v1/conversations/{conv_id}/messages", headers=bearer(token)
    )
    assert resp.status_code == 200
    assert resp.headers.get("X-Scope-Stale") == "true"


async def test_retrieve_ignores_dead_scope_ids(app: FastAPI) -> None:
    """Un id de collection mort dans le scope est simplement ignoré par retrieve —
    la recherche reste opérante sur les collections survivantes (T020)."""
    from chat_seed import make_user, seed_document
    from sqlalchemy.ext.asyncio import AsyncSession

    from helixrag_core.config import Settings
    from helixrag_core.ml.client import FakeMLClient
    from helixrag_core.models import UserRole
    from helixrag_core.retrieval.service import retrieve
    from helixrag_core.retrieval.sqlite_backend import SqliteSearchBackend

    session_factory = app.state.session_factory
    session: AsyncSession
    async with session_factory() as session:
        admin = await make_user(session, "retr-dead@test.dev", role=UserRole.ADMIN)
        collection = await make_collection(session, "Live")
        await seed_document(
            session, collection, title="Guide",
            chunks=["Pour installer ollama telechargez le binaire officiel"],
        )
        await session.commit()

        settings = Settings(
            _env_file=None, env="test",
            database_url="sqlite+aiosqlite:///:memory:",
            jwt_secret="test-secret-key-of-sufficient-length-42",
            admin_email="a@b.dev", admin_password="admin-password-123",
            retrieval_min_score=0.0,
        )
        # Scope = collection vivante + un id mort : le mort est ignoré, on retrouve.
        result = await retrieve(
            session, SqliteSearchBackend(session), FakeMLClient(), settings,
            query="comment installer ollama", user=admin,
            scope_collection_ids=[collection.id, uuid.uuid4()],
        )
        assert result.passages, "les collections vivantes du scope restent interrogeables"


async def test_empty_scope_never_stale(client: AsyncClient, app: FastAPI) -> None:
    token = await login_token(client)  # admin
    resp = await client.post(
        "/api/v1/conversations",
        json={"model_id": "qwen2.5:7b", "scope_collection_ids": []},
        headers=bearer(token),
    )
    conv_id = resp.json()["id"]
    resp = await client.get("/api/v1/conversations", headers=bearer(token))
    conv = next(c for c in resp.json() if c["id"] == conv_id)
    assert conv["scope_stale"] is False
