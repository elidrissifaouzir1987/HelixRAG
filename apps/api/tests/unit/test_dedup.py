"""Déduplication near-dup intra-collection (T032, FR-008).

Deux documents quasi identiques dans la MÊME collection → les chunks du second
sont marqués `duplicate_of` (exclus du service). Collections différentes → jamais
marqués. Le seuil de similarité cosinus est configurable.

Ces tests exercent `find_near_duplicates` sur des vecteurs contrôlés (indépendants
du FakeMLClient) puis vérifient l'intégration end-to-end via l'indexer.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import helixrag_core.models  # noqa: F401 — enregistre tous les modèles
from helixrag_core.db import Base, create_db_engine, create_session_factory
from helixrag_core.ingestion.chunker import ChunkDraft
from helixrag_core.ingestion.dedup import find_near_duplicates
from helixrag_core.ingestion.indexer import index_version
from helixrag_core.models.collection import Collection
from helixrag_core.models.document import (
    Chunk,
    ChunkKind,
    DocType,
    Document,
    DocumentLocation,
    DocumentStatus,
    DocumentVersion,
)
from helixrag_core.models.source import Source

pytestmark = pytest.mark.asyncio


# Session sur SQLite FICHIER (et non ":memory:" partagé) : la file async +
# StaticPool en mémoire souffre d'une course sous pytest-asyncio 1.4 (flush/lecture
# sur la même connexion mais résultats non déterministes). Un fichier temporaire est
# stable et reflète mieux Postgres. Portée fonction : base neuve par test.
@pytest_asyncio.fixture
async def session(tmp_path: Path) -> AsyncIterator[AsyncSession]:
    url = f"sqlite+aiosqlite:///{(tmp_path / 'dedup.sqlite3').as_posix()}"
    engine = create_db_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = create_session_factory(engine)
    async with factory() as db_session:
        yield db_session
    await engine.dispose()


class _VectorML:
    """MLClient minimal : renvoie des vecteurs fixés par appel (déterministe)."""

    def __init__(self, vectors: list[list[float]]) -> None:
        self._vectors = vectors

    async def embed_texts(
        self, texts: list[str], kind: str = "passage"
    ) -> list[list[float]]:
        return [self._vectors[i] for i in range(len(texts))]


async def _make_served_chunk(
    session: AsyncSession,
    *,
    collection_id: uuid.UUID,
    text: str,
    embedding: list[float],
) -> uuid.UUID:
    """Crée une chaîne collection→source→document→version(is_current)→chunk servi."""
    source = Source(
        connector_slug="upload", name=f"src-{uuid.uuid4().hex[:6]}",
        collection_id=collection_id,
    )
    session.add(source)
    document = Document(
        content_hash=uuid.uuid4().hex, title="Doc", doc_type=DocType.TEXT,
        status=DocumentStatus.ACTIVE,
    )
    session.add(document)
    await session.flush()
    session.add(
        DocumentLocation(
            document_id=document.id, source_id=source.id, path=f"/{uuid.uuid4().hex}",
            first_seen_at=_now(), last_seen_at=_now(),
        )
    )
    version = DocumentVersion(
        document_id=document.id, version_no=1, content_hash=document.content_hash,
        blob_key="k", is_current=True,
    )
    session.add(version)
    await session.flush()
    chunk = Chunk(
        version_id=version.id, position=0, text=text, kind=ChunkKind.TEXT,
        embedding=embedding,
    )
    session.add(chunk)
    await session.flush()
    return chunk.id


def _now() -> object:
    from helixrag_core.db import utcnow

    return utcnow()


async def _collection(session: AsyncSession, name: str) -> uuid.UUID:
    col = Collection(name=name)
    session.add(col)
    await session.flush()
    return col.id


# ── find_near_duplicates : cœur du T032 ──────────────────────────────────────


async def test_near_duplicate_detected_same_collection(session: AsyncSession) -> None:
    col = await _collection(session, "C1")
    existing_id = await _make_served_chunk(
        session, collection_id=col, text="alpha", embedding=[1.0, 0.0, 0.0]
    )
    await session.commit()

    # Nouveau chunk quasi identique (cos ≈ 0.9999).
    drafts = [ChunkDraft(text="alpha bis", kind=ChunkKind.TEXT)]
    vectors = [[0.999, 0.01, 0.0]]

    mapping = await find_near_duplicates(
        session,
        collection_id=col,
        drafts_with_vectors=list(zip(drafts, vectors, strict=True)),
        threshold=0.97,
    )
    assert mapping == {0: existing_id}


async def test_not_marked_across_collections(session: AsyncSession) -> None:
    col1 = await _collection(session, "C1")
    col2 = await _collection(session, "C2")
    await _make_served_chunk(
        session, collection_id=col1, text="alpha", embedding=[1.0, 0.0, 0.0]
    )
    await session.commit()

    # Même vecteur mais on cherche dans une AUTRE collection → aucun doublon.
    mapping = await find_near_duplicates(
        session,
        collection_id=col2,
        drafts_with_vectors=[(ChunkDraft(text="alpha", kind=ChunkKind.TEXT), [1.0, 0.0, 0.0])],
        threshold=0.97,
    )
    assert mapping == {}


async def test_below_threshold_not_marked(session: AsyncSession) -> None:
    col = await _collection(session, "C1")
    await _make_served_chunk(
        session, collection_id=col, text="alpha", embedding=[1.0, 0.0, 0.0]
    )
    await session.commit()

    # Orthogonal → cosinus 0 < seuil.
    mapping = await find_near_duplicates(
        session,
        collection_id=col,
        drafts_with_vectors=[(ChunkDraft(text="beta", kind=ChunkKind.TEXT), [0.0, 1.0, 0.0])],
        threshold=0.97,
    )
    assert mapping == {}


async def test_threshold_is_configurable(session: AsyncSession) -> None:
    col = await _collection(session, "C1")
    await _make_served_chunk(
        session, collection_id=col, text="alpha", embedding=[1.0, 0.0, 0.0]
    )
    await session.commit()

    draft = (ChunkDraft(text="x", kind=ChunkKind.TEXT), [0.8, 0.6, 0.0])  # cos = 0.8
    # Seuil haut → non doublon.
    assert await find_near_duplicates(
        session, collection_id=col, drafts_with_vectors=[draft], threshold=0.97
    ) == {}
    # Seuil bas → doublon.
    low = await find_near_duplicates(
        session, collection_id=col, drafts_with_vectors=[draft], threshold=0.7
    )
    assert list(low.keys()) == [0]


async def test_existing_duplicates_excluded_from_lookup(session: AsyncSession) -> None:
    """Un chunk déjà marqué duplicate_of n'est jamais candidat de référence."""
    col = await _collection(session, "C1")
    ref_id = await _make_served_chunk(
        session, collection_id=col, text="alpha", embedding=[1.0, 0.0, 0.0]
    )
    dup_id = await _make_served_chunk(
        session, collection_id=col, text="alpha2", embedding=[1.0, 0.0, 0.0]
    )
    dup = await session.get(Chunk, dup_id)
    assert dup is not None
    dup.duplicate_of = ref_id
    await session.commit()

    mapping = await find_near_duplicates(
        session,
        collection_id=col,
        drafts_with_vectors=[(ChunkDraft(text="q", kind=ChunkKind.TEXT), [1.0, 0.0, 0.0])],
        threshold=0.97,
    )
    # Retourne le chunk de référence, jamais le doublon.
    assert mapping == {0: ref_id}


# ── Intégration indexer : le 2e doc est marqué duplicate_of ───────────────────


async def test_indexer_marks_second_document_as_duplicate(session: AsyncSession) -> None:
    col = await _collection(session, "C1")
    # Premier document servi.
    first_chunk = await _make_served_chunk(
        session, collection_id=col, text="contenu original", embedding=[1.0, 0.0, 0.0]
    )
    await session.commit()

    # Deuxième document, chunk quasi identique, indexé via index_version avec dédup.
    doc2 = Document(
        content_hash=uuid.uuid4().hex, title="Doc2", doc_type=DocType.TEXT,
        status=DocumentStatus.ACTIVE,
    )
    session.add(doc2)
    await session.flush()
    version2 = DocumentVersion(
        document_id=doc2.id, version_no=1, content_hash=doc2.content_hash,
        blob_key="k2", is_current=False,
    )
    session.add(version2)
    await session.flush()

    drafts = [ChunkDraft(text="contenu original v2", kind=ChunkKind.TEXT)]
    ml = _VectorML([[0.999, 0.01, 0.0]])
    await index_version(
        session, ml, document_id=doc2.id, version=version2, drafts=drafts,
        collection_id=col,
    )
    await session.commit()

    new_chunk = await session.scalar(
        select(Chunk).where(Chunk.version_id == version2.id)
    )
    assert new_chunk is not None
    assert new_chunk.duplicate_of == first_chunk


async def test_indexer_without_collection_marks_nothing(session: AsyncSession) -> None:
    """Rétrocompatibilité : sans collection_id, aucune dédup near-dup (comportement 001)."""
    col = await _collection(session, "C1")
    await _make_served_chunk(
        session, collection_id=col, text="orig", embedding=[1.0, 0.0, 0.0]
    )
    await session.commit()

    doc2 = Document(
        content_hash=uuid.uuid4().hex, title="Doc2", doc_type=DocType.TEXT,
        status=DocumentStatus.ACTIVE,
    )
    session.add(doc2)
    await session.flush()
    version2 = DocumentVersion(
        document_id=doc2.id, version_no=1, content_hash=doc2.content_hash,
        blob_key="k2", is_current=False,
    )
    session.add(version2)
    await session.flush()

    ml = _VectorML([[1.0, 0.0, 0.0]])
    await index_version(
        session, ml, document_id=doc2.id, version=version2,
        drafts=[ChunkDraft(text="orig", kind=ChunkKind.TEXT)],
        # collection_id omis
    )
    await session.commit()
    new_chunk = await session.scalar(
        select(Chunk).where(Chunk.version_id == version2.id)
    )
    assert new_chunk is not None
    assert new_chunk.duplicate_of is None
