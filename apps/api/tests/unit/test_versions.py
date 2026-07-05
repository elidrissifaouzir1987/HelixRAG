"""Versionnement d'un document modifié à la source (US3, T029, FR-009).

Contenu v1 ingéré, contenu v2 au MÊME path → version 2 courante, v1 reste
consultable, et les chunks servis (version courante) sont ceux de v2. Test direct
du pipeline : un IngestJob portant `document_id` déclenche une nouvelle version du
même document au lieu d'un document séparé.
"""

from __future__ import annotations

import uuid

from fastapi import FastAPI
from sqlalchemy import select

from helixrag_core.ingestion.indexer import current_version_no
from helixrag_core.ingestion.pipeline import run_ingest_job
from helixrag_core.ml.client import FakeMLClient
from helixrag_core.models import (
    Collection,
    Document,
    DocumentLocation,
    DocumentVersion,
    Source,
)
from helixrag_core.models.document import Chunk
from helixrag_core.models.source import IngestJob, JobStatus, SourceStatus


async def _ingest(app: FastAPI, job_id: uuid.UUID) -> None:
    await run_ingest_job(
        job_id,
        session_factory=app.state.session_factory,
        ml=app.state.ml_client,
        blob_store=app.state.blob_store,
        settings=app.state.settings,
    )


async def test_modified_file_creates_new_version(
    app: FastAPI, fake_ml: FakeMLClient
) -> None:
    factory = app.state.session_factory
    blob_store = app.state.blob_store

    # Fixture : collection + source folder.
    async with factory() as session:
        collection = Collection(name="Docs")
        session.add(collection)
        await session.flush()
        source = Source(
            connector_slug="folder",
            name="Dossier",
            collection_id=collection.id,
            config={"path": "/tmp"},
            status=SourceStatus.ACTIVE,
        )
        session.add(source)
        await session.flush()
        source_id = source.id
        collection_id = collection.id

    # ── v1 : premier contenu au path note.md ──
    v1_key = await blob_store.put(b"# Note\n\nContenu version un.")
    async with factory() as session:
        job = IngestJob(
            source_id=source_id,
            collection_id=collection_id,
            filename="note.md",
            blob_key=v1_key,
        )
        session.add(job)
        await session.flush()
        job1_id = job.id
        await session.commit()
    await _ingest(app, job1_id)

    async with factory() as session:
        doc = await session.scalar(select(Document))
        assert doc is not None
        doc_id = doc.id
        assert await current_version_no(session, doc_id) == 1

    # ── v2 : même path, contenu différent, job portant document_id (re-version) ──
    v2_key = await blob_store.put(b"# Note\n\nContenu version DEUX, revu.")
    async with factory() as session:
        job = IngestJob(
            document_id=doc_id,  # déclenche le versionnement
            source_id=source_id,
            collection_id=collection_id,
            filename="note.md",
            blob_key=v2_key,
        )
        session.add(job)
        await session.flush()
        job2_id = job.id
        await session.commit()
    await _ingest(app, job2_id)

    async with factory() as session:
        # Toujours UN seul document.
        docs = list(await session.scalars(select(Document)))
        assert len(docs) == 1

        versions = list(
            await session.scalars(
                select(DocumentVersion)
                .where(DocumentVersion.document_id == doc_id)
                .order_by(DocumentVersion.version_no)
            )
        )
        assert [v.version_no for v in versions] == [1, 2]
        v1, v2 = versions
        assert v1.is_current is False
        assert v2.is_current is True  # v2 courante

        # Les chunks servis (version courante) sont ceux de v2.
        current = next(v for v in versions if v.is_current)
        chunks = list(
            await session.scalars(select(Chunk).where(Chunk.version_id == current.id))
        )
        assert chunks, "aucun chunk servi"
        served = " ".join(c.text for c in chunks)
        assert "DEUX" in served
        assert "version un" not in served

        # v1 reste consultable (historique).
        v1_chunks = list(
            await session.scalars(select(Chunk).where(Chunk.version_id == v1.id))
        )
        v1_text = " ".join(c.text for c in v1_chunks)
        assert "version un" in v1_text

        # Le job de re-version est terminé et rattaché au bon document.
        job2 = await session.get(IngestJob, job2_id)
        assert job2 is not None
        assert job2.status == JobStatus.DONE
        assert job2.document_id == doc_id

        # Une seule localisation (source_id, path) — pas de doublon.
        locs = list(
            await session.scalars(
                select(DocumentLocation).where(DocumentLocation.source_id == source_id)
            )
        )
        assert len(locs) == 1
        assert locs[0].path == "note.md"


async def test_identical_content_reversion_is_noop(
    app: FastAPI, fake_ml: FakeMLClient
) -> None:
    """Un job re-version dont le contenu est identique retombe sur la dédup : pas
    de nouvelle version.
    """
    factory = app.state.session_factory
    blob_store = app.state.blob_store

    async with factory() as session:
        collection = Collection(name="Docs")
        session.add(collection)
        await session.flush()
        source = Source(
            connector_slug="folder",
            name="Dossier",
            collection_id=collection.id,
            config={},
        )
        session.add(source)
        await session.flush()
        source_id, collection_id = source.id, collection.id

    key = await blob_store.put(b"# Stable\n\nToujours pareil.")
    async with factory() as session:
        job = IngestJob(
            source_id=source_id,
            collection_id=collection_id,
            filename="s.md",
            blob_key=key,
        )
        session.add(job)
        await session.flush()
        job_id = job.id
        await session.commit()
    await _ingest(app, job_id)

    async with factory() as session:
        doc = await session.scalar(select(Document))
        assert doc is not None
        doc_id = doc.id

    # Re-version avec le MÊME contenu.
    async with factory() as session:
        job = IngestJob(
            document_id=doc_id,
            source_id=source_id,
            collection_id=collection_id,
            filename="s.md",
            blob_key=key,
        )
        session.add(job)
        await session.flush()
        job_id2 = job.id
        await session.commit()
    await _ingest(app, job_id2)

    async with factory() as session:
        assert await current_version_no(session, doc_id) == 1  # pas de v2
