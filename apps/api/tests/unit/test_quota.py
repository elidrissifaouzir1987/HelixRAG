"""TDD quota_service + garde de chat (006, R2) — SC-002.

Couvre : quota effectif (global / surcharge utilisateur), consommation du mois,
`ensure_within_quota` (bloqué payant, libre local, illimité), la garde route (402 sur
message payant, OK Ollama), le duel bloqué côté payant (402, pas de duel partiel),
la remontée de quota qui débloque, et l'échéance `resets_at`.
"""

from __future__ import annotations

import json

import pytest
from chat_seed import add_member, make_collection, make_user, seed_document
from conftest import bearer, login_token
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.db import utcnow
from helixrag_core.errors import QuotaExceededError
from helixrag_core.llm.chat import FakeChatProvider
from helixrag_core.models.chat import (
    Conversation,
    ConversationStatus,
    Message,
    MessageRole,
    MessageState,
)
from helixrag_core.services import analytics_service, quota_service

pytestmark = pytest.mark.asyncio

PAID_MODEL = "claude-sonnet-4-5"
LOCAL_MODEL = "qwen2.5:7b"


async def _spend(
    session: AsyncSession, owner_id: object, model_id: str, cost: float
) -> None:
    """Crée une conversation + un message assistant coûtant `cost` (ce mois)."""
    conv = Conversation(
        owner_id=owner_id,  # type: ignore[arg-type]
        title="t", model_id=model_id, scope_collection_ids=[],
        status=ConversationStatus.ACTIVE,
    )
    session.add(conv)
    await session.flush()
    session.add(
        Message(
            conversation_id=conv.id, position=1, role=MessageRole.ASSISTANT,
            content="r", model_id=model_id, state=MessageState.COMPLETE,
            usage={"input_tokens": 1, "output_tokens": 1, "cost_usd": cost},
        )
    )
    await session.flush()


# ── Service : quota effectif + garde ─────────────────────────────────────────


async def test_effective_quota_global_then_override(session: AsyncSession) -> None:
    user = await make_user(session, "eff@test.dev")
    # Aucun réglage → illimité.
    assert await quota_service.effective_quota(session, user) is None
    # Global fixé.
    await quota_service.set_global_quota(session, 5.0)
    assert await quota_service.effective_quota(session, user) == 5.0
    # Surcharge utilisateur prime sur le global.
    user.monthly_cost_quota_usd = 1.5
    assert await quota_service.effective_quota(session, user) == 1.5


async def test_ensure_local_model_never_blocked(session: AsyncSession) -> None:
    user = await make_user(session, "loc@test.dev")
    await quota_service.set_global_quota(session, 0.001)
    await _spend(session, user.id, LOCAL_MODEL, 10.0)
    # Modèle local : jamais bloqué même très au-dessus du quota.
    await quota_service.ensure_within_quota(session, user, LOCAL_MODEL)


async def test_ensure_paid_blocked_when_over_quota(session: AsyncSession) -> None:
    user = await make_user(session, "paid@test.dev")
    await quota_service.set_global_quota(session, 0.10)
    await _spend(session, user.id, PAID_MODEL, 0.10)  # atteint exactement le seuil
    with pytest.raises(QuotaExceededError) as exc:
        await quota_service.ensure_within_quota(session, user, PAID_MODEL)
    details = exc.value.details
    assert details["limit_usd"] == 0.10
    assert details["spent_usd"] == pytest.approx(0.10)
    assert details["model_id"] == PAID_MODEL
    # resets_at = 1er du mois suivant (ISO).
    assert details["resets_at"] == analytics_service.next_month_start(utcnow()).isoformat()


async def test_ensure_paid_allowed_under_quota(session: AsyncSession) -> None:
    user = await make_user(session, "under@test.dev")
    await quota_service.set_global_quota(session, 1.0)
    await _spend(session, user.id, PAID_MODEL, 0.50)  # sous le seuil
    await quota_service.ensure_within_quota(session, user, PAID_MODEL)  # no-op


async def test_ensure_unlimited_never_blocks(session: AsyncSession) -> None:
    user = await make_user(session, "unl@test.dev")
    await _spend(session, user.id, PAID_MODEL, 1000.0)
    # Aucun quota fixé (None) → illimité.
    await quota_service.ensure_within_quota(session, user, PAID_MODEL)


# ── Routes : garde SSE (402) + duel + remontée débloque ──────────────────────


async def _consume_sse(
    client: AsyncClient, url: str, body: dict, token: str
) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    async with client.stream("POST", url, json=body, headers=bearer(token)) as response:
        if response.status_code != 200:
            await response.aread()
            return [("__status__", {"code": response.status_code})]
        event_name = None
        async for line in response.aiter_lines():
            if line.startswith("event:"):
                event_name = line[len("event:"):].strip()
            elif line.startswith("data:") and event_name is not None:
                events.append((event_name, json.loads(line[len("data:"):].strip())))
                event_name = None
    return events


async def _seed_member(app: FastAPI, email: str) -> None:
    async with app.state.session_factory() as session:
        member = await make_user(session, email)
        collection = await make_collection(session, f"C-{email}")
        await add_member(session, collection, member)
        await seed_document(
            session, collection, title="Guide",
            chunks=["Pour installer ollama telechargez le binaire officiel"],
        )
        await session.commit()
    app.state.chat_provider_override = {
        PAID_MODEL: FakeChatProvider(script=["Reponse payante [1]"]),
        LOCAL_MODEL: FakeChatProvider(script=["Reponse locale [1]"]),
    }


async def _set_user_quota_and_spend(
    app: FastAPI, email: str, *, quota: float, spent_model: str, spent: float
) -> None:
    from sqlalchemy import select

    from helixrag_core.models.user import User

    async with app.state.session_factory() as session:
        user = await session.scalar(select(User).where(User.email == email))
        assert user is not None
        user.monthly_cost_quota_usd = quota
        await _spend(session, user.id, spent_model, spent)
        await session.commit()


@pytest.mark.usefixtures("fake_ml")  # le message local streame → retrieval → embed
async def test_paid_message_402_local_ok(client: AsyncClient, app: FastAPI) -> None:
    email = "sc002@test.dev"
    await _seed_member(app, email)
    await _set_user_quota_and_spend(
        app, email, quota=0.001, spent_model=PAID_MODEL, spent=0.01
    )
    token = await login_token(client, email)

    # Conversation sur modèle PAYANT → 402 quota_exceeded avant tout stream.
    resp = await client.post(
        "/api/v1/conversations", json={"model_id": PAID_MODEL}, headers=bearer(token)
    )
    paid_conv = resp.json()["id"]
    events = await _consume_sse(
        client, f"/api/v1/conversations/{paid_conv}/messages",
        {"content": "comment installer ollama"}, token,
    )
    assert events == [("__status__", {"code": 402})]

    # Le message payant est bien refusé AVANT persistance (aucun message créé).
    resp = await client.get(
        f"/api/v1/conversations/{paid_conv}/messages", headers=bearer(token)
    )
    assert resp.json() == []

    # Conversation sur modèle LOCAL → succès (jamais bloqué).
    resp = await client.post(
        "/api/v1/conversations", json={"model_id": LOCAL_MODEL}, headers=bearer(token)
    )
    local_conv = resp.json()["id"]
    events = await _consume_sse(
        client, f"/api/v1/conversations/{local_conv}/messages",
        {"content": "comment installer ollama"}, token,
    )
    names = [e[0] for e in events]
    assert "__status__" not in names
    assert names.count("done") == 1


async def test_duel_blocked_on_paid_branch(client: AsyncClient, app: FastAPI) -> None:
    email = "duelq@test.dev"
    await _seed_member(app, email)
    await _set_user_quota_and_spend(
        app, email, quota=0.001, spent_model=PAID_MODEL, spent=0.01
    )
    token = await login_token(client, email)

    # Conversation locale (branche A libre) + challenger PAYANT (branche B) → 402.
    resp = await client.post(
        "/api/v1/conversations", json={"model_id": LOCAL_MODEL}, headers=bearer(token)
    )
    conv = resp.json()["id"]
    events = await _consume_sse(
        client, f"/api/v1/conversations/{conv}/messages",
        {"content": "comment installer ollama", "duel_model_id": PAID_MODEL}, token,
    )
    # Duel refusé entièrement (pas de duel partiel) : 402 sur la branche payante.
    assert events == [("__status__", {"code": 402})]


@pytest.mark.usefixtures("fake_ml")  # le message débloqué streame → retrieval → embed
async def test_raising_quota_unblocks(client: AsyncClient, app: FastAPI) -> None:
    email = "raise@test.dev"
    await _seed_member(app, email)
    await _set_user_quota_and_spend(
        app, email, quota=0.001, spent_model=PAID_MODEL, spent=0.01
    )
    token = await login_token(client, email)

    resp = await client.post(
        "/api/v1/conversations", json={"model_id": PAID_MODEL}, headers=bearer(token)
    )
    conv = resp.json()["id"]

    # D'abord bloqué.
    events = await _consume_sse(
        client, f"/api/v1/conversations/{conv}/messages",
        {"content": "comment installer ollama"}, token,
    )
    assert events == [("__status__", {"code": 402})]

    # Admin relève le quota de l'utilisateur → débloqué immédiatement (edge case).
    admin_token = await login_token(client)
    from sqlalchemy import select

    from helixrag_core.models.user import User

    async with app.state.session_factory() as session:
        user = await session.scalar(select(User).where(User.email == email))
        assert user is not None
        user_id = str(user.id)
    put = await client.put(
        f"/api/v1/admin/users/{user_id}/quota",
        json={"monthly_usd": 100.0}, headers=bearer(admin_token),
    )
    assert put.status_code == 204

    events = await _consume_sse(
        client, f"/api/v1/conversations/{conv}/messages",
        {"content": "comment installer ollama"}, token,
    )
    names = [e[0] for e in events]
    assert "__status__" not in names
    assert names.count("done") == 1
