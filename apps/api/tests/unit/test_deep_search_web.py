"""Recherche approfondie — outil web opt-in (005, T006, FR-006).

L'outil « web » n'existe dans le plan QUE si la conversation a le web activé ET
qu'un fournisseur est construit. Sinon, une décision « web » du modèle dégrade en
étape vide (jamais implicite).
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import pytest
from chat_seed import make_collection, make_user, seed_document
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import helixrag_core.chat.web_fusion as web_fusion
from helixrag_core.chat.deep_search import _planner_system, run_deep_search
from helixrag_core.chat.service import ChatDeps
from helixrag_core.config import Settings
from helixrag_core.llm.chat import ChatMessage, DeltaEvent, StreamEvent, Usage, UsageEvent
from helixrag_core.ml.client import FakeMLClient
from helixrag_core.models import UserRole
from helixrag_core.models.chat import (
    Citation,
    CitationOrigin,
    Conversation,
    ConversationStatus,
    Message,
    MessageRole,
    MessageState,
)
from helixrag_core.retrieval.sqlite_backend import SqliteSearchBackend
from helixrag_core.websearch.fetch import FetchedPage
from helixrag_core.websearch.provider import FakeWebSearchProvider, WebResult

pytestmark = pytest.mark.asyncio


class ScriptedPlanProvider:
    def __init__(self, plan: list[dict[str, object]], synthesis: str) -> None:
        self._plan = plan
        self._synthesis = synthesis
        self._calls = 0

    async def complete(
        self, *, system: str, messages: list[ChatMessage], model: str
    ) -> str:
        if self._calls >= len(self._plan):
            return json.dumps({"tool": "finish", "label": "fin"})
        entry = self._plan[self._calls]
        self._calls += 1
        return json.dumps(entry)

    async def stream_chat(
        self, *, system: str, messages: list[ChatMessage], model: str
    ) -> AsyncIterator[StreamEvent]:
        yield DeltaEvent(text=self._synthesis)
        yield UsageEvent(usage=Usage(input_tokens=10, output_tokens=5))


def _settings(**over: object) -> Settings:
    base: dict[str, object] = dict(
        _env_file=None, env="test",
        database_url="sqlite+aiosqlite:///:memory:",
        jwt_secret="test-secret-key-of-sufficient-length-42",
        admin_email="a@b.dev", admin_password="admin-password-123",
        retrieval_min_score=0.0,
    )
    base.update(over)
    return Settings(**base)  # type: ignore[arg-type]


async def _conversation(session: AsyncSession, owner_id, *, web_enabled: bool):
    conversation = Conversation(
        owner_id=owner_id, title="t", model_id="qwen2.5:7b",
        scope_collection_ids=[], status=ConversationStatus.ACTIVE,
        web_enabled=web_enabled,
    )
    session.add(conversation)
    await session.flush()
    return conversation


async def _assistant(session: AsyncSession, conversation) -> Message:
    msg = Message(
        conversation_id=conversation.id, position=1, role=MessageRole.ASSISTANT,
        content="", model_id=conversation.model_id, state=MessageState.INTERRUPTED,
    )
    session.add(msg)
    await session.flush()
    return msg


def _patch_fetch(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_fetch(url: str, *, timeout_s: float, max_chars: int) -> FetchedPage:
        return FetchedPage(url=url, title="W", text="Contenu web déterministe.", site="w.test")

    monkeypatch.setattr(web_fusion, "fetch_page", fake_fetch)


async def _run(deps, conversation, user, question, assistant):
    events = []
    async for ev in run_deep_search(
        deps, conversation, user, question,
        assistant_message=assistant, is_first_exchange=True,
    ):
        events.append(ev)
    return events


def test_planner_system_exposes_web_only_when_available() -> None:
    assert '"web"' not in _planner_system(False)
    assert '"web"' in _planner_system(True)


async def test_web_tool_used_when_enabled(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_fetch(monkeypatch)
    collection = await make_collection(session, "A")
    admin = await make_user(session, "ds-web-on@test.dev", role=UserRole.ADMIN)
    await seed_document(session, collection, title="Doc", chunks=["le ciel est bleu"])
    conversation = await _conversation(session, admin.id, web_enabled=True)
    assistant = await _assistant(session, conversation)

    provider = ScriptedPlanProvider(
        plan=[{"tool": "web", "query": "actualité", "label": "web"}],
        synthesis="Réponse citant [1].",
    )
    web = FakeWebSearchProvider(
        results=[WebResult(url="https://w.test/1", title="W", snippet="s", site="w.test")]
    )
    deps = ChatDeps(
        session=session, backend=SqliteSearchBackend(session), ml=FakeMLClient(),
        settings=_settings(), provider=provider, aux_provider=provider, web_provider=web,
    )
    events = await _run(deps, conversation, admin, "actualité", assistant)
    names = [e[0] for e in events]

    assert "web_search" in names
    assert web.queries, "l'outil web a interrogé le fournisseur"
    citations = list(
        await session.scalars(select(Citation).where(Citation.message_id == assistant.id))
    )
    assert any(c.origin == CitationOrigin.WEB for c in citations)


async def test_web_tool_empty_when_disabled(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_fetch(monkeypatch)
    collection = await make_collection(session, "A")
    admin = await make_user(session, "ds-web-off@test.dev", role=UserRole.ADMIN)
    # Corpus pertinent : la synthèse a de quoi répondre même sans web.
    await seed_document(
        session, collection, title="Guide",
        chunks=["Pour installer ollama telechargez le binaire officiel"],
    )
    conversation = await _conversation(session, admin.id, web_enabled=False)
    assistant = await _assistant(session, conversation)

    # Le modèle tente "web" en 1re étape, puis "search" — mais web désactivé.
    provider = ScriptedPlanProvider(
        plan=[
            {"tool": "web", "query": "x", "label": "web"},
            {"tool": "search", "query": "installer ollama", "label": "recherche"},
        ],
        synthesis="Réponse citant [1].",
    )
    web = FakeWebSearchProvider()  # ne doit jamais être appelé
    deps = ChatDeps(
        session=session, backend=SqliteSearchBackend(session), ml=FakeMLClient(),
        settings=_settings(), provider=provider, aux_provider=provider, web_provider=web,
    )
    events = await _run(deps, conversation, admin, "installer ollama", assistant)

    # Web jamais interrogé (opt-in) ; l'étape web est vide, mais aucune requête.
    assert web.queries == []
    assert "web_search" not in [e[0] for e in events]
    web_steps = [d for n, d in events if n == "plan_step" and d["tool"] == "web"]
    assert web_steps, "l'étape web a bien été tentée"
    # Sa résolution finale est « empty » (web non activé), jamais « done ».
    assert web_steps[-1]["status"] == "empty"
