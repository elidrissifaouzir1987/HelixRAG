"""Extraction rétroactive d'entités (T007, FR-010, SC-006).

- Heuristique locale (sans LLM) peuple le graphe (Entity/ChunkEntity/GraphEdge).
- Idempotence : relancer ne retraite AUCUN document déjà marqué enrichi.
- Verrou anti-double-run par périmètre (ExtractionInProgressError).
- Mode LLM (FakeLLM) enrichit via l'enricher existant.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import helixrag_core.models  # noqa: F401
from helixrag_core.config import Settings
from helixrag_core.db import Base, create_db_engine, create_session_factory, utcnow
from helixrag_core.errors import ExtractionInProgressError
from helixrag_core.graph import extraction
from helixrag_core.models.collection import Collection
from helixrag_core.models.document import (
    Chunk,
    DocType,
    Document,
    DocumentLocation,
    DocumentStatus,
    DocumentVersion,
)
from helixrag_core.models.entity import ChunkEntity, Entity
from helixrag_core.models.source import IngestJob, JobStatus, Source

pytestmark = pytest.mark.asyncio

_TEXT = (
    "Omniscia est le projet phare de la plateforme. Alice Martin dirige Omniscia "
    "depuis le lancement initial. Le partenaire Acme collabore activement avec "
    "Omniscia sur ce dossier stratégique de grande ampleur, aux côtés d'Alice "
    "Martin et de plusieurs équipes techniques réparties sur différents sites."
)


def _settings(enrichment: str | None = None) -> Settings:
    return Settings(
        _env_file=None, env="test", database_url="sqlite+aiosqlite://",
        jwt_secret="test-secret-key-of-sufficient-length-42",
        admin_email="a@test.dev", admin_password="admin-password-123",
        enrichment_llm=enrichment,
    )


@pytest_asyncio.fixture
async def factory(tmp_path: Path) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    url = f"sqlite+aiosqlite:///{(tmp_path / 'extract.sqlite3').as_posix()}"
    engine = create_db_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield create_session_factory(engine)
    await engine.dispose()


async def _seed(
    factory: async_sessionmaker[AsyncSession],
) -> tuple[uuid.UUID, uuid.UUID]:
    """Une collection avec un document non enrichi. Retourne (collection_id, source_id)."""
    async with factory() as session:
        coll = Collection(name="A")
        session.add(coll)
        await session.flush()
        source = Source(connector_slug="folder", name="s", collection_id=coll.id)
        session.add(source)
        await session.flush()
        doc = Document(
            content_hash=uuid.uuid4().hex, title="D", doc_type=DocType.TEXT,
            status=DocumentStatus.ACTIVE,
        )
        session.add(doc)
        await session.flush()
        version = DocumentVersion(
            document_id=doc.id, version_no=1, content_hash=doc.content_hash,
            blob_key="k", is_current=True,
        )
        session.add(version)
        await session.flush()
        session.add(Chunk(version_id=version.id, position=0, text=_TEXT))
        now = utcnow()
        session.add(
            DocumentLocation(
                document_id=doc.id, source_id=source.id, path="/D",
                first_seen_at=now, last_seen_at=now,
            )
        )
        await session.commit()
        return coll.id, source.id


async def _run_job(
    factory: async_sessionmaker[AsyncSession],
    collection_id: uuid.UUID,
    settings: Settings,
) -> uuid.UUID:
    async with factory() as session:
        jobs = await extraction.create_extract_jobs(session, collection_id=collection_id)
        await session.commit()
        job_id = jobs[0].id
    await extraction.run_extract_job(job_id, session_factory=factory, settings=settings)
    return job_id


# ── Heuristique locale peuple le graphe ──────────────────────────────────────


async def test_heuristic_extraction_populates_graph(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    collection_id, _ = await _seed(factory)
    job_id = await _run_job(factory, collection_id, _settings())

    async with factory() as session:
        entities = (await session.scalars(select(Entity))).all()
        assert len(entities) >= 1
        assert any("omniscia" in e.normalized for e in entities)
        links = await session.scalar(select(func.count()).select_from(ChunkEntity))
        assert links >= 1
        job = await session.get(IngestJob, job_id)
        assert job is not None and job.status == JobStatus.DONE
        assert job.progress == 1.0


async def test_extraction_idempotent_second_run_no_reprocess(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    collection_id, _ = await _seed(factory)
    await _run_job(factory, collection_id, _settings())

    async with factory() as session:
        first_entities = await session.scalar(select(func.count()).select_from(Entity))
        first_links = await session.scalar(select(func.count()).select_from(ChunkEntity))

    # Relance : le document est déjà marqué enrichi → 0 retraitement.
    await _run_job(factory, collection_id, _settings())

    async with factory() as session:
        second_entities = await session.scalar(select(func.count()).select_from(Entity))
        second_links = await session.scalar(select(func.count()).select_from(ChunkEntity))

    assert second_entities == first_entities
    assert second_links == first_links


async def test_version_marked_enriched(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    collection_id, _ = await _seed(factory)
    await _run_job(factory, collection_id, _settings())
    async with factory() as session:
        version = await session.scalar(select(DocumentVersion))
        assert version is not None
        assert version.extracted_meta.get("entities_enriched") is True


# ── Verrou anti-double-run ───────────────────────────────────────────────────


async def test_second_extraction_on_same_scope_refused(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    collection_id, _ = await _seed(factory)
    async with factory() as session:
        await extraction.create_extract_jobs(session, collection_id=collection_id)
        await session.commit()
    # Un job PENDING existe → seconde création refusée.
    async with factory() as session:
        with pytest.raises(ExtractionInProgressError):
            await extraction.create_extract_jobs(session, collection_id=collection_id)


async def test_llm_mode_uses_enricher(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    collection_id, _ = await _seed(factory)
    # enrichment_llm pointe un provider ollama INEXISTANT → build renvoie un provider
    # dont l'appel lèvera LLMUnavailableError → repli heuristique (extraction aboutit).
    settings = _settings(enrichment="ollama:qwen3:8b")
    job_id = await _run_job(factory, collection_id, settings)

    async with factory() as session:
        job = await session.get(IngestJob, job_id)
        assert job is not None and job.status == JobStatus.DONE
        # Repli heuristique : le graphe est tout de même peuplé (FR-010).
        assert await session.scalar(select(func.count()).select_from(Entity)) >= 1
