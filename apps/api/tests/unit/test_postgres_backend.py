"""PostgresSearchBackend réel (pgvector + FTS) — @pytest.mark.postgres.

Skippé si HELIXRAG_TEST_POSTGRES_URL absent (dev natif sans Docker). Le job CI dédié
(service container pgvector/pgvector:pg17) exécute `alembic upgrade head` puis
`pytest -m postgres` avec cette variable renseignée.
"""

from __future__ import annotations

import os
import uuid

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.db import create_db_engine, create_session_factory, utcnow
from helixrag_core.ml.client import deterministic_vector
from helixrag_core.models import (
    Collection,
    Document,
    DocumentLocation,
    DocumentStatus,
    DocumentVersion,
    Source,
)
from helixrag_core.models.document import Chunk, ChunkKind, DocType
from helixrag_core.retrieval.postgres_backend import PostgresSearchBackend

POSTGRES_URL = os.environ.get("HELIXRAG_TEST_POSTGRES_URL")

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(POSTGRES_URL is None, reason="HELIXRAG_TEST_POSTGRES_URL non défini"),
]


@pytest_asyncio.fixture
async def pg_session() -> AsyncSession:
    assert POSTGRES_URL is not None
    engine = create_db_engine(POSTGRES_URL)
    factory = create_session_factory(engine)
    async with factory() as session:
        yield session
        await session.rollback()
    await engine.dispose()


async def _seed(session: AsyncSession) -> tuple[uuid.UUID, uuid.UUID]:
    collection = Collection(name=f"pg-{uuid.uuid4().hex[:8]}")
    session.add(collection)
    await session.flush()
    source = Source(
        connector_slug="upload", name=f"s-{uuid.uuid4().hex[:6]}",
        collection_id=collection.id, config={}, status="active",  # type: ignore[arg-type]
    )
    session.add(source)
    await session.flush()
    document = Document(
        content_hash=uuid.uuid4().hex, title="Doc", doc_type=DocType.TEXT,
        meta={}, status=DocumentStatus.ACTIVE,
    )
    session.add(document)
    await session.flush()
    session.add(
        DocumentLocation(
            document_id=document.id, source_id=source.id, path="/doc",
            first_seen_at=utcnow(), last_seen_at=utcnow(),
        )
    )
    version = DocumentVersion(
        document_id=document.id, version_no=1, content_hash=document.content_hash,
        blob_key=uuid.uuid4().hex, is_current=True, extracted_meta={},
    )
    session.add(version)
    await session.flush()
    chunk = Chunk(
        version_id=version.id, position=0,
        text="Le produit OMN-1005 est disponible en stock",
        kind=ChunkKind.TEXT, section_path=["Doc"],
        embedding=deterministic_vector("OMN-1005 disponible"),
    )
    session.add(chunk)
    await session.flush()
    return collection.id, chunk.id


async def test_pg_vector_and_lexical_scoped(pg_session: AsyncSession) -> None:
    collection_id, chunk_id = await _seed(pg_session)
    backend = PostgresSearchBackend(pg_session)

    vec = await backend.vector_search(
        deterministic_vector("OMN-1005 disponible"),
        collection_ids=[collection_id], limit=10,
    )
    assert any(h.chunk_id == chunk_id for h in vec)

    lex = await backend.lexical_search(
        "OMN-1005", collection_ids=[collection_id], limit=10
    )
    assert any(h.chunk_id == chunk_id for h in lex)

    # Scope étranger → jamais ce chunk (SC-005).
    other = await backend.lexical_search(
        "OMN-1005", collection_ids=[uuid.uuid4()], limit=10
    )
    assert all(h.chunk_id != chunk_id for h in other)
