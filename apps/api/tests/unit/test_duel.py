"""Duel (T024) : deux modèles, un retrieval partagé, streams entrelacés (sse.md).

Couvre le service (`generate_duel_response`) et les routes (POST message duel + choose).
"""

from __future__ import annotations

import json

import pytest
from chat_seed import add_member, make_collection, make_user, seed_document
from conftest import bearer, login_token
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.chat.service import ChatDeps, generate_duel_response
from helixrag_core.config import Settings
from helixrag_core.llm.chat import FakeChatProvider
from helixrag_core.ml.client import FakeMLClient
from helixrag_core.models import UserRole
from helixrag_core.models.chat import (
    AnswerTrace,
    Citation,
    Conversation,
    ConversationStatus,
    Message,
    MessageRole,
    MessageState,
)
from helixrag_core.retrieval.sqlite_backend import SqliteSearchBackend

pytestmark = pytest.mark.asyncio


def _settings(**over: object) -> Settings:
    base: dict[str, object] = dict(
        _env_file=None,
        env="test",
        database_url="sqlite+aiosqlite:///:memory:",
        jwt_secret="test-secret-key-of-sufficient-length-42",
        admin_email="a@b.dev",
        admin_password="admin-password-123",
        retrieval_min_score=0.0,
    )
    base.update(over)
    return Settings(**base)  # type: ignore[arg-type]


async def _duel_conversation(session: AsyncSession, owner_id: object) -> Conversation:
    conversation = Conversation(
        owner_id=owner_id,  # type: ignore[arg-type]
        title="t",
        model_id="qwen2.5:7b",
        scope_collection_ids=[],
        status=ConversationStatus.ACTIVE,
    )
    session.add(conversation)
    await session.flush()
    return conversation


async def _two_assistants(
    session: AsyncSession, conversation: Conversation, duel_group: object
) -> tuple[Message, Message]:
    import uuid

    grp = duel_group if isinstance(duel_group, uuid.UUID) else uuid.uuid4()
    a = Message(
        conversation_id=conversation.id, position=1, role=MessageRole.ASSISTANT,
        content="", model_id="qwen2.5:7b", state=MessageState.INTERRUPTED, duel_group=grp,
    )
    b = Message(
        conversation_id=conversation.id, position=2, role=MessageRole.ASSISTANT,
        content="", model_id="llama3.3:70b", state=MessageState.INTERRUPTED, duel_group=grp,
    )
    session.add_all([a, b])
    await session.flush()
    return a, b


async def test_duel_shared_retrieval_and_interleaving(session: AsyncSession) -> None:
    import uuid

    collection = await make_collection(session, "A")
    admin = await make_user(session, "duel-admin@test.dev", role=UserRole.ADMIN)
    await seed_document(
        session, collection, title="Guide",
        chunks=["Pour installer ollama telechargez le binaire officiel"],
    )
    conversation = await _duel_conversation(session, admin.id)
    grp = uuid.uuid4()
    msg_a, msg_b = await _two_assistants(session, conversation, grp)

    # Deux providers DISTINCTS, chacun émet un texte identifiable citant [1].
    provider_a = FakeChatProvider(script=["Reponse A [1]"])
    provider_b = FakeChatProvider(script=["Reponse B [1]"])
    deps = ChatDeps(
        session=session, backend=SqliteSearchBackend(session), ml=FakeMLClient(),
        settings=_settings(), provider=provider_a, aux_provider=provider_a,
    )

    events = []
    async for ev in generate_duel_response(
        deps, conversation, admin, "comment installer ollama",
        branch_a=(msg_a, "qwen2.5:7b", provider_a),
        branch_b=(msg_b, "llama3.3:70b", provider_b),
        duel_group=grp, is_first_exchange=True,
    ):
        events.append(ev)

    names = [e[0] for e in events]
    # message_start porte les deux ids de message.
    assert names[0] == "message_start"
    duel_ids = events[0][1]["duel_model_ids"]
    id_set = {d["message_id"] for d in duel_ids}
    assert id_set == {str(msg_a.id), str(msg_b.id)}

    # UN seul event citations partagé (un seul retrieval).
    assert names.count("citations") == 1

    # Deltas porteurs de message_id pour LES DEUX branches (entrelacés).
    delta_mids = {e[1]["message_id"] for e in events if e[0] == "delta"}
    assert delta_mids == {str(msg_a.id), str(msg_b.id)}

    # citations_final + usage par branche ; UN SEUL done final.
    cf_mids = {e[1]["message_id"] for e in events if e[0] == "citations_final"}
    usage_mids = {e[1]["message_id"] for e in events if e[0] == "usage"}
    assert cf_mids == {str(msg_a.id), str(msg_b.id)}
    assert usage_mids == {str(msg_a.id), str(msg_b.id)}
    assert names.count("done") == 1
    assert names[-1] == "done"

    # Pas de suggestions en duel.
    assert "suggestions" not in names

    # Les deux messages persistés, complets, avec leur texte respectif + citations.
    a_db = await session.get(Message, msg_a.id)
    b_db = await session.get(Message, msg_b.id)
    assert a_db is not None and b_db is not None
    assert a_db.state == MessageState.COMPLETE and b_db.state == MessageState.COMPLETE
    assert a_db.content == "Reponse A [1]" and b_db.content == "Reponse B [1]"
    for mid in (msg_a.id, msg_b.id):
        cits = list(
            await session.scalars(select(Citation).where(Citation.message_id == mid))
        )
        assert cits and any(c.was_cited for c in cits)
    # Une trace par message (même retrieval).
    traces = list(
        await session.scalars(
            select(AnswerTrace).where(AnswerTrace.message_id.in_([msg_a.id, msg_b.id]))
        )
    )
    assert len(traces) == 2


async def test_duel_one_provider_errors_other_completes(session: AsyncSession) -> None:
    import uuid

    collection = await make_collection(session, "A")
    admin = await make_user(session, "duel-err@test.dev", role=UserRole.ADMIN)
    await seed_document(
        session, collection, title="Guide",
        chunks=["installer ollama etape par etape sur linux"],
    )
    conversation = await _duel_conversation(session, admin.id)
    grp = uuid.uuid4()
    msg_a, msg_b = await _two_assistants(session, conversation, grp)

    ok = FakeChatProvider(script=["Reponse valide [1]"])
    boom = FakeChatProvider(script=["partiel"], fail_after=0)  # erreur immediate
    deps = ChatDeps(
        session=session, backend=SqliteSearchBackend(session), ml=FakeMLClient(),
        settings=_settings(), provider=ok, aux_provider=ok,
    )

    events = []
    async for ev in generate_duel_response(
        deps, conversation, admin, "installer ollama",
        branch_a=(msg_a, "qwen2.5:7b", ok),
        branch_b=(msg_b, "llama3.3:70b", boom),
        duel_group=grp, is_first_exchange=True,
    ):
        events.append(ev)

    names = [e[0] for e in events]
    # La branche B émet une erreur portant son message_id ; A se finalise normalement.
    errors = [e for e in events if e[0] == "error"]
    assert len(errors) == 1
    assert errors[0][1]["message_id"] == str(msg_b.id)
    # Le done final part quand LES DEUX flux sont terminés.
    assert names.count("done") == 1
    assert names[-1] == "done"

    a_db = await session.get(Message, msg_a.id)
    b_db = await session.get(Message, msg_b.id)
    assert a_db is not None and b_db is not None
    assert a_db.state == MessageState.COMPLETE
    assert b_db.state == MessageState.ERROR


# ── Routes duel + choose ──────────────────────────────────────────────────────


async def _seed_and_override(app: FastAPI, email: str) -> None:
    async with app.state.session_factory() as session:
        member = await make_user(session, email)
        collection = await make_collection(session, "Support")
        await add_member(session, collection, member)
        await seed_document(
            session, collection, title="FAQ",
            chunks=["Pour installer ollama telechargez le binaire depuis le site"],
        )
        await session.commit()
    # Dict override : un provider distinct par modèle (duel réel déterministe).
    app.state.chat_provider_override = {
        "qwen2.5:7b": FakeChatProvider(script=["Reponse locale [1]"]),
        "llama3.3:70b": FakeChatProvider(script=["Reponse challenger [1]"]),
    }


async def _consume_sse(
    client: AsyncClient, url: str, body: dict, token: str
) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    async with client.stream("POST", url, json=body, headers=bearer(token)) as response:
        assert response.status_code == 200, await response.aread()
        event_name = None
        async for line in response.aiter_lines():
            if line.startswith("event:"):
                event_name = line[len("event:"):].strip()
            elif line.startswith("data:") and event_name is not None:
                events.append((event_name, json.loads(line[len("data:"):].strip())))
                event_name = None
    return events


@pytest.mark.usefixtures("fake_ml")  # le stream embarque le retrieval → embed
async def test_duel_route_and_choose(client: AsyncClient, app: FastAPI) -> None:
    await _seed_and_override(app, "duel-route@test.dev")
    token = await login_token(client, "duel-route@test.dev")

    resp = await client.post(
        "/api/v1/conversations", json={"model_id": "qwen2.5:7b"}, headers=bearer(token)
    )
    conv_id = resp.json()["id"]

    events = await _consume_sse(
        client, f"/api/v1/conversations/{conv_id}/messages",
        {"content": "comment installer ollama", "duel_model_id": "llama3.3:70b"}, token,
    )
    names = [e[0] for e in events]
    assert names[0] == "message_start"
    duel_ids = events[0][1]["duel_model_ids"]
    assert len(duel_ids) == 2
    assert names.count("done") == 1

    # Deux réponses assistants persistées, même duel_group.
    resp = await client.get(
        f"/api/v1/conversations/{conv_id}/messages", headers=bearer(token)
    )
    messages = resp.json()
    assistants = [m for m in messages if m["role"] == "assistant"]
    assert len(assistants) == 2
    groups = {m["duel_group"] for m in assistants}
    assert len(groups) == 1 and None not in groups

    # Choix d'une branche → 204.
    chosen = next(m for m in assistants if m["model_id"] == "llama3.3:70b")
    resp = await client.post(
        f"/api/v1/conversations/{conv_id}/duel/choose",
        json={"message_id": chosen["id"]}, headers=bearer(token),
    )
    assert resp.status_code == 204

    # La liste par défaut n'affiche QUE la branche retenue.
    resp = await client.get(
        f"/api/v1/conversations/{conv_id}/messages", headers=bearer(token)
    )
    messages = resp.json()
    assistants = [m for m in messages if m["role"] == "assistant"]
    assert len(assistants) == 1
    assert assistants[0]["id"] == chosen["id"]

    # La conversation a basculé sur le modèle du message choisi.
    resp = await client.get("/api/v1/conversations", headers=bearer(token))
    conv = next(c for c in resp.json() if c["id"] == conv_id)
    assert conv["model_id"] == "llama3.3:70b"

    # Le message perdant reste en base mais supersédé (non listé).
    async with app.state.session_factory() as session:
        import uuid

        all_msgs = list(
            await session.scalars(
                select(Message).where(
                    Message.conversation_id == uuid.UUID(conv_id),
                    Message.role == MessageRole.ASSISTANT,
                )
            )
        )
        assert len(all_msgs) == 2
        superseded = [m for m in all_msgs if m.superseded_by is not None]
        assert len(superseded) == 1
        assert superseded[0].superseded_by == uuid.UUID(chosen["id"])


async def test_choose_unknown_message_404(client: AsyncClient, app: FastAPI) -> None:
    await _seed_and_override(app, "duel-404@test.dev")
    token = await login_token(client, "duel-404@test.dev")
    resp = await client.post(
        "/api/v1/conversations", json={"model_id": "qwen2.5:7b"}, headers=bearer(token)
    )
    conv_id = resp.json()["id"]
    import uuid

    resp = await client.post(
        f"/api/v1/conversations/{conv_id}/duel/choose",
        json={"message_id": str(uuid.uuid4())}, headers=bearer(token),
    )
    assert resp.status_code == 404
