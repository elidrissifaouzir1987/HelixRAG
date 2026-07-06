"""Routes conversations : CRUD, permissions (A ne voit pas B → 404), SSE, 409."""

from __future__ import annotations

import json

import pytest
from chat_seed import add_member, make_collection, make_user, seed_document
from conftest import bearer, create_user_api, login_token
from fastapi import FastAPI
from httpx import AsyncClient

from helixrag_core.llm.chat import FakeChatProvider

pytestmark = pytest.mark.asyncio


async def _seed_corpus(app: FastAPI, member_email: str) -> None:
    """Crée un membre + collection + document, et injecte un provider déterministe."""
    async with app.state.session_factory() as session:
        member = await make_user(session, member_email)
        collection = await make_collection(session, "Support")
        await add_member(session, collection, member)
        await seed_document(
            session, collection, title="FAQ",
            chunks=["Pour installer ollama telechargez le binaire depuis le site"],
        )
        await session.commit()
    app.state.chat_provider_override = FakeChatProvider()


async def test_conversation_crud_and_scope(client: AsyncClient) -> None:
    token = await login_token(client)
    # Création.
    resp = await client.post(
        "/api/v1/conversations",
        json={"model_id": "qwen2.5:7b", "scope_collection_ids": []},
        headers=bearer(token),
    )
    assert resp.status_code == 201, resp.text
    conv_id = resp.json()["id"]

    # Renommage.
    resp = await client.patch(
        f"/api/v1/conversations/{conv_id}",
        json={"title": "Ma conversation"},
        headers=bearer(token),
    )
    assert resp.status_code == 200
    assert resp.json()["title"] == "Ma conversation"

    # Liste (récence).
    resp = await client.get("/api/v1/conversations", headers=bearer(token))
    assert resp.status_code == 200
    assert any(c["id"] == conv_id for c in resp.json())

    # Suppression.
    resp = await client.delete(f"/api/v1/conversations/{conv_id}", headers=bearer(token))
    assert resp.status_code == 204


async def test_user_a_cannot_see_user_b_conversation(client: AsyncClient) -> None:
    admin_token = await login_token(client)
    await create_user_api(client, admin_token, email="alice@test.dev")
    await create_user_api(client, admin_token, email="bob@test.dev")
    alice = await login_token(client, "alice@test.dev")
    bob = await login_token(client, "bob@test.dev")

    resp = await client.post(
        "/api/v1/conversations",
        json={"model_id": "qwen2.5:7b"},
        headers=bearer(alice),
    )
    conv_id = resp.json()["id"]

    # Bob ne voit pas la conversation d'Alice → 404 (jamais 403).
    resp = await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=bearer(bob))
    assert resp.status_code == 404
    resp = await client.patch(
        f"/api/v1/conversations/{conv_id}", json={"title": "hack"}, headers=bearer(bob)
    )
    assert resp.status_code == 404


@pytest.mark.usefixtures("fake_ml")  # le stream embarque le retrieval → embed
async def test_post_message_sse_flow(client: AsyncClient, app: FastAPI) -> None:
    await _seed_corpus(app, "member-sse@test.dev")
    token = await login_token(client, "member-sse@test.dev")

    resp = await client.post(
        "/api/v1/conversations",
        json={"model_id": "qwen2.5:7b"},
        headers=bearer(token),
    )
    conv_id = resp.json()["id"]

    events = await _consume_sse(
        client, f"/api/v1/conversations/{conv_id}/messages",
        {"content": "comment installer ollama"}, token,
    )
    names = [e[0] for e in events]
    assert names[0] == "message_start"
    assert "citations" in names and "delta" in names
    assert names[-1] == "done"

    # Le message est persisté et relisible.
    resp = await client.get(
        f"/api/v1/conversations/{conv_id}/messages", headers=bearer(token)
    )
    assert resp.status_code == 200
    messages = resp.json()
    assert any(m["role"] == "assistant" and m["state"] == "complete" for m in messages)
    assistant = next(m for m in messages if m["role"] == "assistant")
    assert assistant["citations"], "citations résolues renvoyées"


async def test_generation_lock_409(client: AsyncClient, app: FastAPI) -> None:
    await _seed_corpus(app, "member-lock@test.dev")
    token = await login_token(client, "member-lock@test.dev")
    resp = await client.post(
        "/api/v1/conversations", json={"model_id": "qwen2.5:7b"}, headers=bearer(token)
    )
    conv_id = resp.json()["id"]

    # Acquiert manuellement le verrou pour simuler une génération active.
    import asyncio
    import uuid

    lock = asyncio.Lock()
    await lock.acquire()
    app.state.conversation_locks = {uuid.UUID(conv_id): lock}
    try:
        resp = await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"content": "question"},
            headers=bearer(token),
        )
        assert resp.status_code == 409
        assert resp.json()["error"]["code"] == "generation_in_progress"
    finally:
        lock.release()


async def _consume_sse(
    client: AsyncClient, url: str, body: dict, token: str
) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    async with client.stream(
        "POST", url, json=body, headers=bearer(token)
    ) as response:
        assert response.status_code == 200, await response.aread()
        event_name = None
        async for line in response.aiter_lines():
            if line.startswith("event:"):
                event_name = line[len("event:"):].strip()
            elif line.startswith("data:") and event_name is not None:
                data = json.loads(line[len("data:"):].strip())
                events.append((event_name, data))
                event_name = None
    return events


async def test_admin_traces_route_rbac(client, fake_ml) -> None:  # type: ignore[no-untyped-def]
    from conftest import bearer, create_user_api, login_token

    admin_token = await login_token(client)
    await create_user_api(client, admin_token, email="curieux@test.dev")
    member_token = await login_token(client, email="curieux@test.dev")

    import uuid

    unknown = uuid.uuid4()
    # Admin : 404 propre sur message inconnu (route existante et protégée)
    response = await client.get(f"/api/v1/admin/traces/{unknown}", headers=bearer(admin_token))
    assert response.status_code == 404
    # Non-admin : accès refusé
    response = await client.get(f"/api/v1/admin/traces/{unknown}", headers=bearer(member_token))
    assert response.status_code == 403
