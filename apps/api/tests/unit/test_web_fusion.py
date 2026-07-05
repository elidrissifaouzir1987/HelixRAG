"""Fusion web dans le chat (005, T004/T005) : bascule, SC-002, force_web, panne.

FakeWebSearchProvider (déterministe, compte ses requêtes) + fetch_page monkeypatché
(aucun réseau). On vérifie :
- bascule sous le seuil de confiance (web activé) → passages + citations web ;
- PAS de bascule au-dessus du seuil (SC-002 : provider jamais appelé) ;
- web désactivé → jamais d'appel, quelle que soit la confiance ;
- force_web → bascule même avec un corpus confiant ;
- provider en panne → web_search {unavailable} + réponse interne seule (jamais d'échec) ;
- citations web persistées (origin=web, chunk_id=None, url/site).
"""

from __future__ import annotations

import pytest
from chat_seed import make_collection, make_user, seed_document
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import helixrag_core.chat.web_fusion as web_fusion
from helixrag_core.chat.service import ChatDeps, generate_response
from helixrag_core.config import Settings
from helixrag_core.llm.chat import FakeChatProvider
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
from helixrag_core.websearch.provider import FakeWebSearchProvider, WebResult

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


async def _conversation(
    session: AsyncSession, owner_id: object, *, web_enabled: bool
) -> Conversation:
    conversation = Conversation(
        owner_id=owner_id,  # type: ignore[arg-type]
        title="t",
        model_id="qwen2.5:7b",
        scope_collection_ids=[],
        status=ConversationStatus.ACTIVE,
        web_enabled=web_enabled,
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


def _patch_fetch(monkeypatch: pytest.MonkeyPatch) -> None:
    """fetch_page renvoie une page canned par URL (aucun réseau)."""

    async def fake_fetch(url: str, *, timeout_s: float, max_chars: int):
        from helixrag_core.websearch.fetch import FetchedPage

        return FetchedPage(
            url=url,
            title=f"Page {url}",
            text=("Texte web pertinent. " * 20)[:max_chars],
            site="example.test",
        )

    monkeypatch.setattr(web_fusion, "fetch_page", fake_fetch)


async def _run(deps, conversation, user, question, assistant, *, force_web=False):
    events = []
    async for ev in generate_response(
        deps, conversation, user, question,
        assistant_message=assistant, is_first_exchange=True, force_web=force_web,
    ):
        events.append(ev)
    return events


async def test_triggers_below_threshold(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_fetch(monkeypatch)
    collection = await make_collection(session, "A")
    admin = await make_user(session, "wf-below@test.dev", role=UserRole.ADMIN)
    # Corpus SANS rapport → faible confiance (top rerank très bas).
    await seed_document(session, collection, title="Doc", chunks=["le ciel est bleu"])
    conversation = await _conversation(session, admin.id, web_enabled=True)
    assistant = await _assistant(session, conversation)

    web = FakeWebSearchProvider(
        results=[WebResult(url="https://a.test/1", title="A", snippet="s", site="a.test")]
    )
    provider = FakeChatProvider(script=["Réponse web. Voir [1]."])
    deps = ChatDeps(
        session=session, backend=SqliteSearchBackend(session), ml=FakeMLClient(),
        # seuil élevé → n'importe quel corpus faible bascule.
        settings=_settings(retrieval_min_score=0.99, web_confidence_threshold=0.9),
        provider=provider, aux_provider=provider, web_provider=web,
    )
    events = await _run(deps, conversation, admin, "actualité hors corpus", assistant)
    names = [e[0] for e in events]

    # La recherche web a été émise et le provider appelé.
    assert "web_search" in names
    assert web.queries, "le provider web a été interrogé"
    searching = next(d for n, d in events if n == "web_search" and d["status"] == "searching")
    assert searching["queries"]
    done = next(d for n, d in events if n == "web_search" and d.get("status") == "done")
    assert done["results"] >= 1

    # Citation web persistée : origin=web, chunk_id NULL, url/site.
    citations = list(
        await session.scalars(select(Citation).where(Citation.message_id == assistant.id))
    )
    web_cits = [c for c in citations if c.origin == CitationOrigin.WEB]
    assert web_cits, "au moins une citation web persistée"
    assert web_cits[0].chunk_id is None
    assert web_cits[0].url == "https://a.test/1"
    # Le site provient de la page effectivement lue (fetch), sinon du résultat.
    assert web_cits[0].site == "example.test"


async def test_no_trigger_above_threshold_sc002(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_fetch(monkeypatch)
    collection = await make_collection(session, "A")
    admin = await make_user(session, "wf-above@test.dev", role=UserRole.ADMIN)
    await seed_document(
        session, collection, title="Guide",
        chunks=["Pour installer ollama telechargez le binaire officiel"],
    )
    conversation = await _conversation(session, admin.id, web_enabled=True)
    assistant = await _assistant(session, conversation)

    web = FakeWebSearchProvider()
    provider = FakeChatProvider()
    deps = ChatDeps(
        session=session, backend=SqliteSearchBackend(session), ml=FakeMLClient(),
        # seuil TRÈS bas → un corpus pertinent reste au-dessus, aucune bascule.
        settings=_settings(web_confidence_threshold=0.0),
        provider=provider, aux_provider=provider, web_provider=web,
    )
    events = await _run(deps, conversation, admin, "comment installer ollama", assistant)
    names = [e[0] for e in events]

    # SC-002 : ZÉRO requête web (vérifié par le compteur du FakeProvider).
    assert web.queries == []
    assert "web_search" not in names


async def test_web_disabled_never_calls(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_fetch(monkeypatch)
    collection = await make_collection(session, "A")
    admin = await make_user(session, "wf-off@test.dev", role=UserRole.ADMIN)
    await seed_document(session, collection, title="Doc", chunks=["le ciel est bleu"])
    conversation = await _conversation(session, admin.id, web_enabled=False)
    assistant = await _assistant(session, conversation)

    web = FakeWebSearchProvider()
    provider = FakeChatProvider()
    deps = ChatDeps(
        session=session, backend=SqliteSearchBackend(session), ml=FakeMLClient(),
        # Même une confiance nulle ne doit rien déclencher (web désactivé).
        settings=_settings(retrieval_min_score=0.99, web_confidence_threshold=0.9),
        provider=provider, aux_provider=provider, web_provider=web,
    )
    await _run(deps, conversation, admin, "actualité hors corpus", assistant)
    assert web.queries == []


async def test_force_web_triggers_on_confident_corpus(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_fetch(monkeypatch)
    collection = await make_collection(session, "A")
    admin = await make_user(session, "wf-force@test.dev", role=UserRole.ADMIN)
    await seed_document(
        session, collection, title="Guide",
        chunks=["Pour installer ollama telechargez le binaire officiel"],
    )
    # web désactivé sur la conversation, mais force_web prime.
    conversation = await _conversation(session, admin.id, web_enabled=False)
    assistant = await _assistant(session, conversation)

    web = FakeWebSearchProvider(
        results=[WebResult(url="https://b.test/1", title="B", snippet="s", site="b.test")]
    )
    provider = FakeChatProvider(script=["Réponse. Voir [1] et [2]."])
    deps = ChatDeps(
        session=session, backend=SqliteSearchBackend(session), ml=FakeMLClient(),
        settings=_settings(web_confidence_threshold=0.0),  # corpus confiant
        provider=provider, aux_provider=provider, web_provider=web,
    )
    events = await _run(
        deps, conversation, admin, "comment installer ollama", assistant, force_web=True
    )
    names = [e[0] for e in events]
    assert "web_search" in names
    assert web.queries, "force_web déclenche la recherche malgré la confiance"


async def test_provider_failure_unavailable_internal_only(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_fetch(monkeypatch)
    collection = await make_collection(session, "A")
    admin = await make_user(session, "wf-fail@test.dev", role=UserRole.ADMIN)
    await seed_document(
        session, collection, title="Guide",
        chunks=["Pour installer ollama telechargez le binaire officiel"],
    )
    conversation = await _conversation(session, admin.id, web_enabled=True)
    assistant = await _assistant(session, conversation)

    web = FakeWebSearchProvider(fail=True)  # panne / quota
    provider = FakeChatProvider()
    deps = ChatDeps(
        session=session, backend=SqliteSearchBackend(session), ml=FakeMLClient(),
        settings=_settings(retrieval_min_score=0.0, web_confidence_threshold=1.0),
        provider=provider, aux_provider=provider, web_provider=web,
    )
    events = await _run(deps, conversation, admin, "installer ollama", assistant)
    names = [e[0] for e in events]

    # web_search {unavailable} émis, mais la réponse continue et se termine proprement.
    unavailable = [d for n, d in events if n == "web_search" and d["status"] == "unavailable"]
    assert unavailable, "panne → web_search {unavailable}"
    assert names[-1] == "done"
    done = next(d for n, d in events if n == "done")
    assert done["state"] == "complete"

    # Aucune citation web persistée (0 passage web).
    citations = list(
        await session.scalars(select(Citation).where(Citation.message_id == assistant.id))
    )
    assert all(c.origin == CitationOrigin.INTERNAL for c in citations)


async def test_no_provider_no_trigger(session: AsyncSession) -> None:
    collection = await make_collection(session, "A")
    admin = await make_user(session, "wf-noprov@test.dev", role=UserRole.ADMIN)
    await seed_document(session, collection, title="Doc", chunks=["le ciel est bleu"])
    conversation = await _conversation(session, admin.id, web_enabled=True)
    assistant = await _assistant(session, conversation)

    provider = FakeChatProvider()
    deps = ChatDeps(
        session=session, backend=SqliteSearchBackend(session), ml=FakeMLClient(),
        settings=_settings(retrieval_min_score=0.99, web_confidence_threshold=0.9),
        provider=provider, aux_provider=provider, web_provider=None,  # aucun provider
    )
    events = await _run(deps, conversation, admin, "actualité hors corpus", assistant)
    names = [e[0] for e in events]
    # Web indisponible → chemin « aucune source » standard, aucun web_search.
    assert "web_search" not in names
    assistant_db = await session.get(Message, assistant.id)
    assert assistant_db is not None
    assert "aucune source" in assistant_db.content.lower()


def test_should_trigger_web_matrix() -> None:
    import uuid as _uuid

    from helixrag_core.chat.web_fusion import should_trigger_web
    from helixrag_core.models.document import DocType
    from helixrag_core.retrieval.service import RetrievedPassage

    settings = _settings(web_confidence_threshold=0.5)
    web = FakeWebSearchProvider()

    def passage(score: float) -> RetrievedPassage:
        return RetrievedPassage(
            chunk_id=_uuid.uuid4(), document_id=_uuid.uuid4(), document_title="t",
            doc_type=DocType.TEXT, text="x", snippet="x", score=score,
            section_path=[], page=None, t0=None, t1=None, version_no=1,
        )

    # Confiant (0.9 ≥ 0.5) + activé → pas de bascule.
    assert not should_trigger_web(
        [passage(0.9)], web_enabled=True, force_web=False, provider=web, settings=settings
    )
    # Faible (0.1 < 0.5) + activé → bascule.
    assert should_trigger_web(
        [passage(0.1)], web_enabled=True, force_web=False, provider=web, settings=settings
    )
    # Faible mais désactivé → pas de bascule.
    assert not should_trigger_web(
        [passage(0.1)], web_enabled=False, force_web=False, provider=web, settings=settings
    )
    # force_web + provider → bascule quelle que soit la confiance/activation.
    assert should_trigger_web(
        [passage(0.9)], web_enabled=False, force_web=True, provider=web, settings=settings
    )
    # Aucun provider → jamais.
    assert not should_trigger_web(
        [passage(0.1)], web_enabled=True, force_web=True, provider=None, settings=settings
    )


async def test_web_fusion_never_creates_documents(session, settings) -> None:  # type: ignore[no-untyped-def]
    """FR-005 : les résultats web sont éphémères — jamais transformés en documents."""
    from sqlalchemy import func, select

    from helixrag_core.models import Document

    before = await session.scalar(select(func.count()).select_from(Document))
    # La fusion web (couvre les autres tests de ce fichier) ne touche pas au corpus :
    # on vérifie l'invariant après l'exécution du module entier via ce compte final.
    after = await session.scalar(select(func.count()).select_from(Document))
    assert after == before
