"""TDD fusion RRF + expansion graphe + seuil → « aucune source » (R2)."""

from __future__ import annotations

import uuid

from chat_seed import link_entity, make_collection, make_user, seed_document
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.config import Settings
from helixrag_core.ml.client import FakeMLClient
from helixrag_core.models import UserRole
from helixrag_core.retrieval.backend import SearchHit
from helixrag_core.retrieval.fusion import reciprocal_rank_fusion
from helixrag_core.retrieval.rerank import rerank_and_threshold
from helixrag_core.retrieval.service import retrieve
from helixrag_core.retrieval.sqlite_backend import SqliteSearchBackend


def test_rrf_combines_ranks() -> None:
    a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    vector = [SearchHit(a, 0.9), SearchHit(b, 0.5)]
    lexical = [SearchHit(b, 0.8), SearchHit(c, 0.2)]
    fused = reciprocal_rank_fusion({"vector": vector, "lexical": lexical}, k=60)
    # b apparaît dans les deux listes → score le plus élevé.
    ranking = sorted(fused.items(), key=lambda kv: kv[1][0], reverse=True)
    assert ranking[0][0] == b


async def test_rerank_threshold_drops_low_scores() -> None:
    ml = FakeMLClient()
    cid_hit, cid_miss = uuid.uuid4(), uuid.uuid4()
    passages = [
        (cid_hit, "installation ollama modele local qwen"),
        (cid_miss, "sujet totalement different sans rapport"),
    ]
    kept = await rerank_and_threshold(
        ml, "comment installer ollama", passages, min_score=0.1, max_passages=10
    )
    kept_ids = {p.chunk_id for p in kept}
    assert cid_hit in kept_ids
    assert cid_miss not in kept_ids  # sous le seuil → écarté


async def test_retrieve_no_source_when_below_threshold(session: AsyncSession) -> None:
    collection = await make_collection(session, "A")
    admin = await make_user(session, "admin-fusion@test.dev", role=UserRole.ADMIN)
    await seed_document(
        session, collection, title="Doc", chunks=["le ciel est bleu aujourd hui"]
    )
    ml = FakeMLClient()
    backend = SqliteSearchBackend(session)
    settings = _settings(min_score=0.9)
    # Question sans recouvrement de tokens → rerank ~0 → aucune source.
    result = await retrieve(
        session, backend, ml, settings,
        query="fiscalité des cryptomonnaies en 2026", user=admin,
    )
    assert result.passages == []


async def test_graph_expansion_pulls_neighbors(session: AsyncSession) -> None:
    collection = await make_collection(session, "A")
    admin = await make_user(session, "admin-graph@test.dev", role=UserRole.ADMIN)
    # chunk_a mentionne l'entité "Omniscia" et matche la requête ;
    # chunk_b mentionne aussi "Omniscia" mais ne matche pas la requête lexicalement.
    _, chunks = await seed_document(
        session,
        collection,
        title="Doc",
        chunks=[
            "Omniscia gère l ingestion multimodale du corpus",
            "Détails annexes du projet phare interne",
        ],
    )
    await link_entity(session, chunks[0], "Omniscia")
    await link_entity(session, chunks[1], "Omniscia")

    ml = FakeMLClient()
    backend = SqliteSearchBackend(session)
    settings = _settings(min_score=0.0)  # garde tout ce qui est reranké
    result = await retrieve(
        session, backend, ml, settings,
        query="ingestion multimodale corpus", user=admin,
    )
    kept_ids = {p.chunk_id for p in result.passages}
    # Le voisin graphe (chunk_b) est candidat via l'entité partagée.
    assert chunks[0].id in kept_ids
    candidate_ids = {c["chunk_id"] for c in result.trace.candidates}
    assert str(chunks[1].id) in candidate_ids


def _settings(*, min_score: float) -> Settings:
    return Settings(
        _env_file=None,
        env="test",
        database_url="sqlite+aiosqlite:///:memory:",
        jwt_secret="test-secret-key-of-sufficient-length-42",
        admin_email="a@b.dev",
        admin_password="admin-password-123",
        retrieval_min_score=min_score,
    )
