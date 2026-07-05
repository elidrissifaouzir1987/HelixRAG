"""TDD analytics_service (006, R1) — chiffres exacts sur fixtures + base vide.

Vérifie les agrégats du tableau de bord admin sur un corpus construit à la main
(volumes, coûts mois/total par provider/modèle, taux « aucune source » sur 30 j,
top documents cités, questions récentes, consommation par utilisateur) et le cas base
vide (zéros propres, jamais d'exception).
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from chat_seed import make_collection, make_user, seed_document
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.chat.prompts import NO_SOURCE_ANSWER
from helixrag_core.db import utcnow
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
from helixrag_core.services import analytics_service

pytestmark = pytest.mark.asyncio


async def _conversation(
    session: AsyncSession, owner_id: object, model_id: str = "claude-sonnet-4-5"
) -> Conversation:
    conversation = Conversation(
        owner_id=owner_id,  # type: ignore[arg-type]
        title="t",
        model_id=model_id,
        scope_collection_ids=[],
        status=ConversationStatus.ACTIVE,
    )
    session.add(conversation)
    await session.flush()
    return conversation


async def _assistant(
    session: AsyncSession,
    conversation: Conversation,
    *,
    position: int,
    model_id: str,
    cost: float,
    content: str = "Réponse [1]",
    created_at: object = None,
) -> Message:
    message = Message(
        conversation_id=conversation.id,
        position=position,
        role=MessageRole.ASSISTANT,
        content=content,
        model_id=model_id,
        usage={"input_tokens": 100, "output_tokens": 50, "cost_usd": cost},
        state=MessageState.COMPLETE,
    )
    session.add(message)
    await session.flush()
    if created_at is not None:
        message.created_at = created_at  # type: ignore[assignment]
        await session.flush()
    return message


async def _user_question(
    session: AsyncSession,
    conversation: Conversation,
    *,
    position: int,
    content: str,
) -> Message:
    message = Message(
        conversation_id=conversation.id,
        position=position,
        role=MessageRole.USER,
        content=content,
        state=MessageState.COMPLETE,
    )
    session.add(message)
    await session.flush()
    return message


async def test_empty_base_is_all_zeros(session: AsyncSession) -> None:
    # « Base vide » = aucune activité ; l'admin de bootstrap est le seul utilisateur.
    stats = await analytics_service.compute_admin_stats(session)
    assert stats.volumes.documents == 0
    assert stats.volumes.chunks == 0
    assert stats.volumes.entities == 0
    assert stats.volumes.conversations == 0
    assert stats.volumes.users == 1  # admin de bootstrap uniquement
    assert stats.costs.month_usd == 0.0
    assert stats.costs.total_usd == 0.0
    assert stats.costs.by_provider == []
    assert stats.costs.by_model == []
    assert stats.quality.no_source_rate_30d == 0.0
    assert stats.quality.top_documents == []
    assert stats.quality.recent_questions == []
    assert stats.health.api is True
    assert stats.health.ml is False
    assert stats.health.ollama is False
    assert stats.health.pending_jobs == 0
    assert stats.health.sources_in_error == 0
    # Seul l'admin de bootstrap, sans consommation ni quota propre.
    assert len(stats.users) == 1
    assert stats.users[0]["month_cost_usd"] == 0.0
    assert stats.users[0]["quota_usd"] is None


async def test_volumes_exact(session: AsyncSession) -> None:
    collection = await make_collection(session, "Vol")
    user = await make_user(session, "vol@test.dev", role=UserRole.ADMIN)
    await seed_document(session, collection, title="D1", chunks=["a", "b", "c"])
    await seed_document(session, collection, title="D2", chunks=["d", "e"])
    await _conversation(session, user.id)
    await session.commit()

    volumes = await analytics_service.compute_volumes(session)
    assert volumes.documents == 2
    assert volumes.chunks == 5
    assert volumes.conversations == 1
    assert volumes.users == 2  # admin de bootstrap + l'utilisateur créé


async def test_costs_by_provider_and_model_and_month(session: AsyncSession) -> None:
    user = await make_user(session, "cost@test.dev", role=UserRole.ADMIN)
    conv = await _conversation(session, user.id, model_id="claude-sonnet-4-5")
    now = utcnow()
    last_month = analytics_service.month_start(now) - timedelta(days=2)

    # Ce mois : sonnet 0.10 + haiku 0.02 (deux modèles, provider anthropic).
    await _assistant(session, conv, position=1, model_id="claude-sonnet-4-5", cost=0.10)
    await _assistant(session, conv, position=2, model_id="claude-haiku-4-5", cost=0.02)
    # Ce mois : gpt-4o 0.05 (provider openai).
    await _assistant(session, conv, position=3, model_id="gpt-4o", cost=0.05)
    # Mois précédent : compte dans le total, PAS dans le mois.
    await _assistant(
        session, conv, position=4, model_id="gpt-4o", cost=1.00, created_at=last_month
    )
    await session.commit()

    costs = await analytics_service.compute_costs(session, now=now)
    assert costs.month_usd == pytest.approx(0.17)
    assert costs.total_usd == pytest.approx(1.17)

    by_provider = {row["provider"]: row["month_usd"] for row in costs.by_provider}
    assert by_provider["anthropic"] == pytest.approx(0.12)
    assert by_provider["openai"] == pytest.approx(0.05)

    by_model = {row["model_id"]: row for row in costs.by_model}
    # gpt-4o : 2 messages au total (mois + mois précédent), 0.05 sur le mois.
    assert by_model["gpt-4o"]["messages"] == 2
    assert by_model["gpt-4o"]["month_usd"] == pytest.approx(0.05)
    assert by_model["claude-sonnet-4-5"]["messages"] == 1


async def test_local_model_maps_to_autre_provider(session: AsyncSession) -> None:
    user = await make_user(session, "local@test.dev", role=UserRole.ADMIN)
    conv = await _conversation(session, user.id, model_id="qwen2.5:7b")
    await _assistant(session, conv, position=1, model_id="qwen2.5:7b", cost=0.0)
    await session.commit()

    costs = await analytics_service.compute_costs(session)
    providers = {row["provider"] for row in costs.by_provider}
    assert providers == {"autre"}
    assert costs.month_usd == 0.0


async def test_no_source_rate_30d(session: AsyncSession) -> None:
    user = await make_user(session, "ns@test.dev", role=UserRole.ADMIN)
    conv = await _conversation(session, user.id)
    now = utcnow()
    # 3 réponses assistants dans la fenêtre : 1 « aucune source ».
    await _assistant(
        session, conv, position=1, model_id="claude-sonnet-4-5", cost=0.0,
        content=NO_SOURCE_ANSWER,
    )
    await _assistant(session, conv, position=2, model_id="claude-sonnet-4-5", cost=0.01)
    await _assistant(session, conv, position=3, model_id="claude-sonnet-4-5", cost=0.01)
    # 1 réponse « aucune source » hors fenêtre (40 j) : ignorée.
    await _assistant(
        session, conv, position=4, model_id="claude-sonnet-4-5", cost=0.0,
        content=NO_SOURCE_ANSWER, created_at=now - timedelta(days=40),
    )
    await session.commit()

    rate = await analytics_service.compute_no_source_rate_30d(session, now=now)
    assert rate == pytest.approx(1 / 3, abs=1e-4)


async def test_top_documents_by_internal_citations(session: AsyncSession) -> None:
    collection = await make_collection(session, "Top")
    user = await make_user(session, "top@test.dev", role=UserRole.ADMIN)
    _, chunks_a = await seed_document(session, collection, title="Doc A", chunks=["x"])
    _, chunks_b = await seed_document(session, collection, title="Doc B", chunks=["y"])
    conv = await _conversation(session, user.id)
    msg = await _assistant(session, conv, position=1, model_id="claude-sonnet-4-5", cost=0.0)

    # Doc A cité 2 fois (was_cited), Doc B cité 1 fois ; une citation web ignorée.
    def cite(chunk_id: object, rank: int, was_cited: bool) -> Citation:
        return Citation(
            message_id=msg.id, chunk_id=chunk_id,  # type: ignore[arg-type]
            origin=CitationOrigin.INTERNAL, rank=rank, score=0.9, snippet="s",
            version_no=1, was_cited=was_cited,
        )

    session.add_all(
        [
            cite(chunks_a[0].id, 1, True),
            cite(chunks_a[0].id, 2, True),
            cite(chunks_b[0].id, 3, True),
            # Non citée (was_cited False) → ignorée.
            cite(chunks_b[0].id, 4, False),
            # Citation web → ignorée (origin web, chunk None).
            Citation(
                message_id=msg.id, chunk_id=None, origin=CitationOrigin.WEB,
                rank=5, score=0.5, snippet="w", url="http://x", version_no=0,
                was_cited=True,
            ),
        ]
    )
    await session.commit()

    top = await analytics_service.compute_top_documents(session)
    assert top[0]["title"] == "Doc A"
    assert top[0]["citations"] == 2
    assert top[1]["title"] == "Doc B"
    assert top[1]["citations"] == 1


async def test_recent_questions_and_user_consumption(session: AsyncSession) -> None:
    user = await make_user(session, "rq@test.dev", role=UserRole.ADMIN)
    conv = await _conversation(session, user.id, model_id="gpt-4o")
    await _user_question(session, conv, position=1, content="Première question ?")
    await _assistant(session, conv, position=2, model_id="gpt-4o", cost=0.30)
    await _user_question(session, conv, position=3, content="Deuxième question ?")
    await _assistant(session, conv, position=4, model_id="gpt-4o", cost=0.20)
    await session.commit()

    questions = await analytics_service.compute_recent_questions(session)
    # Les plus récentes d'abord ; le modèle de la conversation est reporté.
    assert questions[0]["content"] == "Deuxième question ?"
    assert questions[0]["model_id"] == "gpt-4o"
    assert len(questions) == 2

    consumption = await analytics_service.compute_user_consumption(session)
    row = next(r for r in consumption if r["email"] == "rq@test.dev")
    assert row["month_cost_usd"] == pytest.approx(0.50)
    assert row["quota_usd"] is None
