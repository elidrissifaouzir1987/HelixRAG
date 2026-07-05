"""TDD SqliteSearchBackend : cosinus scopé, lexical exact, near-dup exclus (R1)."""

from __future__ import annotations

import pytest
from chat_seed import make_collection, seed_document
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.ml.client import deterministic_vector
from helixrag_core.retrieval.sqlite_backend import SqliteSearchBackend

pytestmark = pytest.mark.asyncio


async def test_vector_search_scoped_returns_closest(session: AsyncSession) -> None:
    collection = await make_collection(session, "A")
    _, chunks = await seed_document(
        session,
        collection,
        title="Doc",
        chunks=["le chat dort", "le chien court", "la voiture roule"],
        embed_query="le chat dort",
    )
    backend = SqliteSearchBackend(session)
    query_vec = deterministic_vector("le chat dort")
    hits = await backend.vector_search(query_vec, collection_ids=[collection.id], limit=3)

    assert hits, "au moins un hit attendu"
    # Le chunk dont l'embedding == vecteur requête doit être top-1 (cosinus = 1).
    assert hits[0].chunk_id == chunks[0].id
    assert hits[0].score == pytest.approx(1.0, abs=1e-6)


async def test_vector_search_excludes_other_collection(session: AsyncSession) -> None:
    a = await make_collection(session, "A")
    b = await make_collection(session, "B")
    await seed_document(session, a, title="DocA", chunks=["contenu A"], embed_query="cible")
    _, b_chunks = await seed_document(
        session, b, title="DocB", chunks=["contenu B"], embed_query="cible"
    )
    backend = SqliteSearchBackend(session)
    query_vec = deterministic_vector("cible")

    # Scopé à A : jamais un chunk de B (SC-005).
    hits = await backend.vector_search(query_vec, collection_ids=[a.id], limit=10)
    ids = {h.chunk_id for h in hits}
    assert b_chunks[0].id not in ids


async def test_lexical_search_exact_code(session: AsyncSession) -> None:
    collection = await make_collection(session, "A")
    _, chunks = await seed_document(
        session,
        collection,
        title="Catalogue",
        chunks=[
            "Le produit OMN-1005 est en rupture de stock.",
            "Généralités sur la gamme sans référence précise.",
        ],
    )
    backend = SqliteSearchBackend(session)
    hits = await backend.lexical_search(
        "disponibilité de OMN-1005 ?", collection_ids=[collection.id], limit=5
    )
    assert hits
    assert hits[0].chunk_id == chunks[0].id  # celui qui contient le code exact


async def test_empty_scope_returns_nothing(session: AsyncSession) -> None:
    collection = await make_collection(session, "A")
    await seed_document(session, collection, title="Doc", chunks=["texte"], embed_query="q")
    backend = SqliteSearchBackend(session)
    # Scope explicitement vide → aucune fuite.
    assert await backend.vector_search(
        deterministic_vector("q"), collection_ids=[], limit=5
    ) == []
    assert await backend.lexical_search("texte", collection_ids=[], limit=5) == []


async def test_near_dup_excluded(session: AsyncSession) -> None:
    collection = await make_collection(session, "A")
    _, chunks = await seed_document(
        session, collection, title="Doc", chunks=["original OMN-1005", "copie OMN-1005"]
    )
    # Marque le 2e chunk comme near-dup du 1er.
    chunks[1].duplicate_of = chunks[0].id
    await session.flush()

    backend = SqliteSearchBackend(session)
    hits = await backend.lexical_search(
        "OMN-1005", collection_ids=[collection.id], limit=10
    )
    ids = {h.chunk_id for h in hits}
    assert chunks[1].id not in ids  # le doublon ne remonte jamais
    assert chunks[0].id in ids
