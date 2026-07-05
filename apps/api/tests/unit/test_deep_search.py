"""TDD recherche approfondie (US3, FR-009, R3/R4) — plan piloté par le code + synthèse.

Couvre le service `run_deep_search` (plan 2 étapes + finish, plafond, étape vide, JSON
invalide → finish, passages dédupliqués, synthèse citée) et le conflit route duel+deep.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import pytest
from chat_seed import add_member, link_entity, make_collection, make_user, seed_document
from conftest import bearer, login_token
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.chat.deep_search import StaticGraphTools, run_deep_search
from helixrag_core.chat.service import ChatDeps
from helixrag_core.config import Settings
from helixrag_core.llm.chat import (
    ChatMessage,
    DeltaEvent,
    StreamEvent,
    Usage,
    UsageEvent,
)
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
from helixrag_core.models.document import DocType
from helixrag_core.models.entity import EntityKind
from helixrag_core.retrieval.service import RetrievedPassage
from helixrag_core.retrieval.sqlite_backend import SqliteSearchBackend

pytestmark = pytest.mark.asyncio


class ScriptedPlanProvider:
    """Provider où `complete` déroule un script de décisions de plan (JSON) et
    `stream_chat` streame une synthèse citant [1] (déterministe, sans réseau)."""

    def __init__(self, plan: list[dict[str, object] | str], synthesis: str) -> None:
        # Chaque entrée : dict → sérialisé JSON ; str → renvoyé tel quel (JSON invalide).
        self._plan = plan
        self._synthesis = synthesis
        self._plan_calls = 0
        self.stream_calls = 0

    async def complete(
        self, *, system: str, messages: list[ChatMessage], model: str
    ) -> str:
        if self._plan_calls >= len(self._plan):
            return json.dumps({"tool": "finish", "label": "fin"})
        entry = self._plan[self._plan_calls]
        self._plan_calls += 1
        return entry if isinstance(entry, str) else json.dumps(entry)

    async def stream_chat(
        self, *, system: str, messages: list[ChatMessage], model: str
    ) -> AsyncIterator[StreamEvent]:
        self.stream_calls += 1
        yield DeltaEvent(text=self._synthesis)
        yield UsageEvent(usage=Usage(input_tokens=10, output_tokens=5))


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


async def _new_conversation(session: AsyncSession, owner_id: object) -> Conversation:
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


async def _assistant(session: AsyncSession, conversation: Conversation) -> Message:
    msg = Message(
        conversation_id=conversation.id,
        position=1,
        role=MessageRole.ASSISTANT,
        content="",
        model_id=conversation.model_id,
        state=MessageState.INTERRUPTED,
    )
    session.add(msg)
    await session.flush()
    return msg


def _deps(session: AsyncSession, provider: object, **over: object) -> ChatDeps:
    return ChatDeps(
        session=session,
        backend=SqliteSearchBackend(session),
        ml=FakeMLClient(),
        settings=_settings(**over),
        provider=provider,  # type: ignore[arg-type]
        aux_provider=provider,  # type: ignore[arg-type]
    )


async def _run(deps, conversation, user, question, assistant, **kw):
    events = []
    async for ev in run_deep_search(
        deps, conversation, user, question,
        assistant_message=assistant, is_first_exchange=True, **kw,
    ):
        events.append(ev)
    return events


def _plan_steps(events: list[tuple[str, dict]]) -> list[dict]:
    return [e[1] for e in events if e[0] == "plan_step"]


async def test_two_search_steps_then_finish_synthesis(session: AsyncSession) -> None:
    collection = await make_collection(session, "A")
    admin = await make_user(session, "deep-2steps@test.dev", role=UserRole.ADMIN)
    await seed_document(
        session, collection, title="Guide",
        chunks=["Pour installer ollama telechargez le binaire officiel"],
    )
    conversation = await _new_conversation(session, admin.id)
    assistant = await _assistant(session, conversation)

    provider = ScriptedPlanProvider(
        plan=[
            {"tool": "search", "query": "installer ollama", "label": "Installation"},
            {"tool": "search", "query": "binaire ollama", "label": "Binaire"},
            {"tool": "finish", "label": "Synthèse"},
        ],
        synthesis="Voici la synthèse citée [1].",
    )
    deps = _deps(session, provider)
    events = await _run(deps, conversation, admin, "comment installer ollama", assistant)
    names = [e[0] for e in events]

    assert names[0] == "message_start"
    steps = _plan_steps(events)
    # Deux étapes search : chacune running puis done/empty.
    running = [s for s in steps if s["status"] == "running"]
    assert len(running) == 2
    assert all(s["tool"] == "search" for s in running)
    # Indices croissants 1,2 et intitulés présents.
    assert [s["index"] for s in running] == [1, 2]
    assert all(s["label"] for s in steps)

    # citations émis avant la synthèse ; synthèse streamée ; done complet.
    assert "citations" in names
    assert names.index("citations") < names.index("delta")
    assert names[-1] == "done"
    assert next(e for e in events if e[0] == "done")[1]["state"] == "complete"

    # Persistance : message complet, citations, plan dans la trace.
    assistant_db = await session.get(Message, assistant.id)
    assert assistant_db is not None
    assert assistant_db.state == MessageState.COMPLETE
    cits = list(
        await session.scalars(select(Citation).where(Citation.message_id == assistant.id))
    )
    assert cits and any(c.was_cited for c in cits)
    trace = await session.scalar(
        select(AnswerTrace).where(AnswerTrace.message_id == assistant.id)
    )
    assert trace is not None
    plan_entries = [c for c in trace.candidates if c.get("kind") == "plan_step"]
    assert len(plan_entries) == 2  # une entrée finale par étape (done state)
    assert all(e["tool"] == "search" for e in plan_entries)


async def test_step_cap_forces_finish(session: AsyncSession) -> None:
    collection = await make_collection(session, "A")
    admin = await make_user(session, "deep-cap@test.dev", role=UserRole.ADMIN)
    await seed_document(session, collection, title="Doc", chunks=["installer ollama"])
    conversation = await _new_conversation(session, admin.id)
    assistant = await _assistant(session, conversation)

    # Le modèle ne dit JAMAIS finish : le plafond doit interrompre la boucle.
    provider = ScriptedPlanProvider(
        plan=[{"tool": "search", "query": "installer ollama", "label": f"e{i}"} for i in range(20)],
        synthesis="Synthèse plafonnée [1].",
    )
    deps = _deps(session, provider, deep_search_max_steps=3)
    events = await _run(deps, conversation, admin, "installer ollama", assistant)

    running = [s for s in _plan_steps(events) if s["status"] == "running"]
    assert len(running) == 3  # plafond respecté
    assert events[-1][0] == "done"
    assistant_db = await session.get(Message, assistant.id)
    assert assistant_db is not None and assistant_db.state == MessageState.COMPLETE


async def test_empty_step_is_assumed(session: AsyncSession) -> None:
    collection = await make_collection(session, "A")
    admin = await make_user(session, "deep-empty@test.dev", role=UserRole.ADMIN)
    await seed_document(session, collection, title="Doc", chunks=["installer ollama"])
    conversation = await _new_conversation(session, admin.id)
    assistant = await _assistant(session, conversation)

    # timeline sans graph tools → étape vide ; puis un search qui remonte un passage.
    provider = ScriptedPlanProvider(
        plan=[
            {"tool": "timeline", "entity": "Inconnu", "label": "Chronologie"},
            {"tool": "search", "query": "installer ollama", "label": "Recherche"},
            {"tool": "finish", "label": "fin"},
        ],
        synthesis="Synthèse [1].",
    )
    deps = _deps(session, provider)
    events = await _run(deps, conversation, admin, "chronologie", assistant)

    steps = _plan_steps(events)
    finals = {s["index"]: s["status"] for s in steps if s["status"] != "running"}
    assert finals[1] == "empty"  # timeline sans graph → vide, assumée
    assert finals[2] == "done"  # search a trouvé
    assert events[-1][0] == "done"


async def test_invalid_json_twice_forces_finish(session: AsyncSession) -> None:
    collection = await make_collection(session, "A")
    admin = await make_user(session, "deep-badjson@test.dev", role=UserRole.ADMIN)
    await seed_document(session, collection, title="Doc", chunks=["installer ollama"])
    conversation = await _new_conversation(session, admin.id)
    assistant = await _assistant(session, conversation)

    # Deux sorties invalides d'affilée → finish forcé, AUCUNE source → aucune-source.
    provider = ScriptedPlanProvider(
        plan=["pas du json", "toujours pas {"],
        synthesis="jamais atteinte",
    )
    deps = _deps(session, provider)
    events = await _run(deps, conversation, admin, "question", assistant)
    names = [e[0] for e in events]

    assert _plan_steps(events) == []  # aucune étape valide exécutée
    assert provider.stream_calls == 0  # pas de synthèse LLM (aucune source)
    assert names[-1] == "done"
    citations_event = next(e for e in events if e[0] == "citations")
    assert citations_event[1]["passages"] == []
    assistant_db = await session.get(Message, assistant.id)
    assert assistant_db is not None
    assert assistant_db.state == MessageState.COMPLETE
    assert "aucune source" in assistant_db.content.lower()


async def test_passages_deduplicated_across_steps(session: AsyncSession) -> None:
    collection = await make_collection(session, "A")
    admin = await make_user(session, "deep-dedup@test.dev", role=UserRole.ADMIN)
    await seed_document(session, collection, title="Doc", chunks=["installer ollama binaire"])
    conversation = await _new_conversation(session, admin.id)
    assistant = await _assistant(session, conversation)

    # Un passage graphe partagé + deux étodes corrélation renvoyant le MÊME passage.
    shared = RetrievedPassage(
        chunk_id=__import__("uuid").uuid4(),
        document_id=__import__("uuid").uuid4(),
        document_title="Doc graphe",
        doc_type=DocType.TEXT,
        text="Passage corrélé unique.",
        snippet="Passage corrélé unique.",
        score=0.9,
        section_path=["S"],
        page=None,
        t0=None,
        t1=None,
        version_no=1,
    )
    graph = StaticGraphTools(timeline=[shared], entity_map=[shared])
    provider = ScriptedPlanProvider(
        plan=[
            {"tool": "timeline", "entity": "X", "label": "Chronologie"},
            {"tool": "entity_map", "entity": "X", "label": "Carte"},
            {"tool": "finish", "label": "fin"},
        ],
        synthesis="Synthèse citée [1].",
    )
    deps = _deps(session, provider)
    events = await _run(deps, conversation, admin, "carte", assistant, graph=graph)

    steps = {s["index"]: s for s in _plan_steps(events) if s["status"] != "running"}
    assert steps[1]["found"] == 1  # timeline ajoute le passage
    assert steps[2]["found"] == 0  # entity_map = doublon dédupliqué

    citations_event = next(e for e in events if e[0] == "citations")
    assert len(citations_event[1]["passages"]) == 1  # un seul passage accumulé


async def test_real_graph_tools_timeline_step_wired(session: AsyncSession) -> None:
    """Branchement RÉEL de graph/ (aucun override `graph=`) : une étape timeline est
    exécutée par l'adaptateur `GraphCorrelationTools` sans erreur dure.

    Le module `graph/` étant développé EN PARALLÈLE, une corrélation encore instable
    dégrade proprement en `empty` (jamais `error`) — l'adaptateur capture. Ce test
    verrouille le branchement et la robustesse, indépendamment de l'état de `graph/`."""
    collection = await make_collection(session, "A")
    admin = await make_user(session, "deep-realgraph@test.dev", role=UserRole.ADMIN)
    _, chunks = await seed_document(
        session, collection, title="Dossier Omniscia",
        chunks=["Le projet Omniscia a démarré en 2024 avec trois ingénieurs."],
    )
    await link_entity(session, chunks[0], "Omniscia", kind=EntityKind.PROJECT)
    conversation = await _new_conversation(session, admin.id)
    assistant = await _assistant(session, conversation)

    provider = ScriptedPlanProvider(
        plan=[
            {"tool": "timeline", "entity": "Omniscia", "label": "Chronologie Omniscia"},
            {"tool": "search", "query": "projet Omniscia 2024", "label": "Recherche"},
            {"tool": "finish", "label": "fin"},
        ],
        synthesis="Synthèse de la chronologie [1].",
    )
    deps = _deps(session, provider)
    # PAS de graph= : run_deep_search résout l'adaptateur réel via resolve_graph_tools.
    events = await _run(deps, conversation, admin, "chronologie du projet Omniscia", assistant)

    steps = {s["index"]: s for s in _plan_steps(events) if s["status"] != "running"}
    # L'étape timeline est bien exécutée par l'adaptateur réel, jamais en erreur dure.
    assert steps[1]["tool"] == "timeline"
    assert steps[1]["status"] in ("done", "empty")
    # La recherche suit : "done" si elle apporte du neuf, "empty" si la timeline a
    # déjà accumulé le même passage (dédup inter-étapes) — jamais "error".
    assert steps[2]["status"] in ("done", "empty")
    # Au moins UNE étape a alimenté la synthèse : des citations existent.
    citations_event = next(e for e in events if e[0] == "citations")
    assert len(citations_event[1]["passages"]) >= 1
    assert events[-1][0] == "done"
    assistant_db = await session.get(Message, assistant.id)
    assert assistant_db is not None and assistant_db.state == MessageState.COMPLETE


# ── Route : duel + deep_search = 409 ──────────────────────────────────────────


async def test_route_duel_and_deep_search_conflict(client: AsyncClient, app: FastAPI) -> None:
    from helixrag_core.llm.chat import FakeChatProvider

    async with app.state.session_factory() as session:
        member = await make_user(session, "deep-conflict@test.dev")
        collection = await make_collection(session, "Support")
        await add_member(session, collection, member)
        await seed_document(
            session, collection, title="FAQ", chunks=["installer ollama depuis le site"]
        )
        await session.commit()
    app.state.chat_provider_override = FakeChatProvider(script=["Reponse [1]"])
    token = await login_token(client, "deep-conflict@test.dev")

    resp = await client.post(
        "/api/v1/conversations", json={"model_id": "qwen2.5:7b"}, headers=bearer(token)
    )
    conv_id = resp.json()["id"]

    resp = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"content": "compare", "duel_model_id": "llama3.3:70b", "deep_search": True},
        headers=bearer(token),
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "deep_search_duel_conflict"


async def test_route_deep_search_streams_plan_steps(
    client: AsyncClient, app: FastAPI
) -> None:
    async with app.state.session_factory() as session:
        member = await make_user(session, "deep-route@test.dev")
        collection = await make_collection(session, "Support")
        await add_member(session, collection, member)
        await seed_document(
            session, collection, title="FAQ",
            chunks=["Pour installer ollama telechargez le binaire depuis le site"],
        )
        await session.commit()
    app.state.chat_provider_override = ScriptedPlanProvider(
        plan=[
            {"tool": "search", "query": "installer ollama", "label": "Recherche"},
            {"tool": "finish", "label": "fin"},
        ],
        synthesis="Synthèse citée [1].",
    )
    token = await login_token(client, "deep-route@test.dev")

    resp = await client.post(
        "/api/v1/conversations", json={"model_id": "qwen2.5:7b"}, headers=bearer(token)
    )
    conv_id = resp.json()["id"]

    events: list[tuple[str, dict]] = []
    async with client.stream(
        "POST", f"/api/v1/conversations/{conv_id}/messages",
        json={"content": "comment installer ollama", "deep_search": True},
        headers=bearer(token),
    ) as response:
        assert response.status_code == 200, await response.aread()
        event_name = None
        async for line in response.aiter_lines():
            if line.startswith("event:"):
                event_name = line[len("event:"):].strip()
            elif line.startswith("data:") and event_name is not None:
                events.append((event_name, json.loads(line[len("data:"):].strip())))
                event_name = None

    names = [e[0] for e in events]
    assert names[0] == "message_start"
    plan = [e[1] for e in events if e[0] == "plan_step"]
    assert plan and any(s["status"] == "running" for s in plan)
    assert plan[0]["tool"] == "search"
    assert names[-1] == "done"
