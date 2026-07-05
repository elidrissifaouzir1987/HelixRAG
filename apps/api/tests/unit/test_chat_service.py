"""TDD chat/service : flux SSE complet, aucune source, interruption, trace (US1)."""

from __future__ import annotations

import pytest
from chat_seed import make_collection, make_user, seed_document
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.chat.service import ChatDeps, generate_response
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


async def _new_conversation(
    session: AsyncSession, owner_id: object
) -> Conversation:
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


async def _run(deps: ChatDeps, conversation, user, question, assistant, first=True):
    events = []
    async for ev in generate_response(
        deps, conversation, user, question,
        assistant_message=assistant, is_first_exchange=first,
    ):
        events.append(ev)
    return events


async def test_full_sse_flow_with_citation(session: AsyncSession) -> None:
    collection = await make_collection(session, "A")
    admin = await make_user(session, "chat-admin@test.dev", role=UserRole.ADMIN)
    await seed_document(
        session, collection, title="Guide",
        chunks=["Pour installer ollama telechargez le binaire officiel"],
    )
    conversation = await _new_conversation(session, admin.id)
    assistant = await _assistant(session, conversation)

    provider = FakeChatProvider()  # cite [1] car des passages sont fournis
    deps = ChatDeps(
        session=session, backend=SqliteSearchBackend(session), ml=FakeMLClient(),
        settings=_settings(), provider=provider, aux_provider=provider,
    )
    events = await _run(deps, conversation, admin, "comment installer ollama", assistant)
    names = [e[0] for e in events]

    assert names[0] == "message_start"
    assert "citations" in names
    # citations émis AVANT le premier delta.
    assert names.index("citations") < names.index("delta")
    assert names[-1] == "done"
    assert ("citations_final" in names) and ("usage" in names)

    # Persistance : citations + trace + message complet.
    assistant_db = await session.get(Message, assistant.id)
    assert assistant_db is not None
    assert assistant_db.state == MessageState.COMPLETE
    citations = list(
        await session.scalars(select(Citation).where(Citation.message_id == assistant.id))
    )
    assert citations, "au moins une citation persistée"
    assert any(c.was_cited for c in citations), "le [1] cité est marqué was_cited"
    trace = await session.scalar(
        select(AnswerTrace).where(AnswerTrace.message_id == assistant.id)
    )
    assert trace is not None and trace.kept


async def test_no_source_path_without_llm(session: AsyncSession) -> None:
    collection = await make_collection(session, "A")
    admin = await make_user(session, "chat-nosrc@test.dev", role=UserRole.ADMIN)
    await seed_document(session, collection, title="Doc", chunks=["le ciel est bleu"])
    conversation = await _new_conversation(session, admin.id)
    assistant = await _assistant(session, conversation)

    provider = FakeChatProvider()
    deps = ChatDeps(
        session=session, backend=SqliteSearchBackend(session), ml=FakeMLClient(),
        settings=_settings(retrieval_min_score=0.99),  # rien ne passe le seuil
        provider=provider, aux_provider=provider,
    )
    events = await _run(
        deps, conversation, admin, "question hors sujet cryptomonnaies", assistant
    )
    names = [e[0] for e in events]
    # Aucune génération LLM sourcée : le provider n'est jamais appelé pour le stream.
    assert provider.calls == [] or all(c.get("mode") == "complete" for c in provider.calls)
    citations_event = next(e for e in events if e[0] == "citations")
    assert citations_event[1]["passages"] == []
    assert names[-1] == "done"

    assistant_db = await session.get(Message, assistant.id)
    assert assistant_db is not None
    assert assistant_db.state == MessageState.COMPLETE
    assert "aucune source" in assistant_db.content.lower()


async def test_interruption_marks_message(session: AsyncSession) -> None:
    collection = await make_collection(session, "A")
    admin = await make_user(session, "chat-int@test.dev", role=UserRole.ADMIN)
    await seed_document(
        session, collection, title="Doc", chunks=["installer ollama etape par etape"]
    )
    conversation = await _new_conversation(session, admin.id)
    assistant = await _assistant(session, conversation)

    # Provider qui émet 1 delta puis une erreur (coupure fournisseur).
    provider = FakeChatProvider(
        script=["Début de réponse partielle [1]", " suite jamais émise"], fail_after=1
    )
    deps = ChatDeps(
        session=session, backend=SqliteSearchBackend(session), ml=FakeMLClient(),
        settings=_settings(), provider=provider, aux_provider=provider,
    )
    events = await _run(deps, conversation, admin, "installer ollama", assistant)
    names = [e[0] for e in events]
    assert "error" in names
    assert names[-1] == "done"
    done = next(e for e in events if e[0] == "done")
    assert done[1]["state"] == "interrupted"

    assistant_db = await session.get(Message, assistant.id)
    assert assistant_db is not None
    assert assistant_db.state == MessageState.INTERRUPTED
    assert assistant_db.content  # le partiel est conservé


def test_truncate_history_keeps_recent_suffix() -> None:
    from helixrag_core.chat.service import truncate_history
    from helixrag_core.llm.chat import ChatMessage

    history = [ChatMessage(role="user", content="x" * 100) for _ in range(10)]
    kept = truncate_history(history, max_chars=350)
    assert len(kept) == 3  # suffixe le plus récent dans le budget
    assert kept == history[-3:]

    # Le dernier message est conservé même s'il dépasse seul le budget.
    huge = [ChatMessage(role="user", content="y" * 1000)]
    assert truncate_history(huge, max_chars=100) == huge
    assert truncate_history([], max_chars=100) == []
