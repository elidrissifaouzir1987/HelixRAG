"""Tests des fondations 002 : IR, BlobStore, types vecteur, JobQueue, FakeML."""

import asyncio
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.ir import (
    DocumentIR,
    Heading,
    IRMetadata,
    Paragraph,
    Table,
    TranscriptSegment,
)
from helixrag_core.jobs.queue import LocalJobQueue, requeue_orphans
from helixrag_core.ml.client import FakeMLClient, deterministic_vector
from helixrag_core.models import Chunk, IngestJob, JobStatus
from helixrag_core.models.document import EMBEDDING_DIM
from helixrag_core.stores.blob import LocalDiskBlobStore
from helixrag_core.stores.vector import EmbeddingVector

# ── IR ────────────────────────────────────────────────────────────────────────


def test_ir_roundtrip_with_discriminated_blocks() -> None:
    ir = DocumentIR(
        metadata=IRMetadata(title="Rapport", page_count=2),
        blocks=[
            Heading(level=1, text="Titre", page=1),
            Paragraph(text="Contenu.", page=1, section_path=["Titre"]),
            Table(rows=[["A", "B"], ["1", "2"]], page=2, section_path=["Titre"]),
            TranscriptSegment(text="Bonjour", t0=0.0, t1=1.5, speaker="SPEAKER_00"),
        ],
    )
    restored = DocumentIR.model_validate_json(ir.model_dump_json())
    assert restored == ir
    assert restored.blocks[2].kind == "table"


def test_table_to_markdown() -> None:
    table = Table(rows=[["Nom", "Âge"], ["Alice", "30"]])
    md = table.to_markdown()
    assert "| Nom | Âge |" in md and "| Alice | 30 |" in md


# ── BlobStore ────────────────────────────────────────────────────────────────


async def test_blob_store_put_get_idempotent(tmp_path: Path) -> None:
    store = LocalDiskBlobStore(tmp_path)
    key1 = await store.put(b"contenu")
    key2 = await store.put(b"contenu")
    assert key1 == key2  # dédup naturelle par sha256
    assert await store.get(key1) == b"contenu"
    assert await store.exists(key1)
    assert not await store.exists("0" * 64)
    assert (await store.path(key1)).exists()


# ── Types vecteur portables (R2) ─────────────────────────────────────────────


def test_embedding_vector_compiles_on_both_dialects() -> None:
    column_type = EmbeddingVector(EMBEDDING_DIM)
    pg = column_type.load_dialect_impl(postgresql.dialect())
    lite = column_type.load_dialect_impl(sqlite.dialect())
    assert "VECTOR" in str(pg).upper() or pg.__class__.__name__.lower() == "vector"
    assert "TEXT" in str(lite).upper()


async def test_chunk_embedding_roundtrip_sqlite(session: AsyncSession) -> None:
    # session vient du socle (SQLite mémoire) — le vecteur passe en JSON.
    from datetime import UTC, datetime

    from helixrag_core.models import Document, DocumentVersion
    from helixrag_core.models.document import DocType

    doc = Document(content_hash="a" * 64, title="t", doc_type=DocType.TEXT)
    session.add(doc)
    await session.flush()
    version = DocumentVersion(
        document_id=doc.id, version_no=1, content_hash="a" * 64, blob_key="k", is_current=True
    )
    session.add(version)
    await session.flush()
    vector = deterministic_vector("bonjour")
    session.add(Chunk(version_id=version.id, position=0, text="bonjour", embedding=vector))
    await session.commit()

    stored = await session.scalar(select(Chunk).where(Chunk.version_id == version.id))
    assert stored is not None and stored.embedding is not None
    assert len(stored.embedding) == EMBEDDING_DIM
    assert stored.embedding == pytest.approx(vector)
    _ = datetime.now(UTC)  # garde l'import utile si le modèle évolue


# ── LocalJobQueue (R1) ───────────────────────────────────────────────────────


async def test_local_queue_executes_and_survives_handler_errors() -> None:
    queue = LocalJobQueue(concurrency=2)
    done: list[int] = []

    async def ok_handler(value: int) -> None:
        done.append(value)

    async def bad_handler() -> None:
        raise RuntimeError("boom")

    queue.register("ok", ok_handler)
    queue.register("bad", bad_handler)
    await queue.start()
    await queue.enqueue("bad")
    for i in range(3):
        await queue.enqueue("ok", value=i)
    await asyncio.wait_for(queue.join(), timeout=5)
    await queue.stop()
    assert sorted(done) == [0, 1, 2]  # l'erreur n'a tué aucun worker


async def test_enqueue_unknown_handler_rejected() -> None:
    queue = LocalJobQueue()
    with pytest.raises(KeyError):
        await queue.enqueue("inconnu")


async def test_requeue_orphans_resets_running_jobs(app, session: AsyncSession) -> None:  # type: ignore[no-untyped-def]
    from helixrag_core.models import Collection, Source

    collection = Collection(name="C-orphans")
    session.add(collection)
    await session.flush()
    source = Source(connector_slug="upload", name="up", collection_id=collection.id)
    session.add(source)
    await session.flush()
    for status in (JobStatus.RUNNING, JobStatus.PENDING, JobStatus.DONE):
        session.add(
            IngestJob(
                source_id=source.id,
                collection_id=collection.id,
                filename=f"f-{status}.pdf",
                status=status,
            )
        )
    await session.commit()

    queue = LocalJobQueue()
    seen: list[uuid.UUID] = []

    async def handler(job_id: uuid.UUID) -> None:
        seen.append(job_id)

    queue.register("ingest_document", handler)
    count = await requeue_orphans(app.state.session_factory, queue)
    assert count == 2  # running→pending + pending ; done intact

    statuses = (await session.execute(select(IngestJob.status))).scalars().all()
    assert statuses.count(JobStatus.RUNNING) == 0


# ── FakeMLClient ─────────────────────────────────────────────────────────────


async def test_fake_ml_client_deterministic() -> None:
    fake = FakeMLClient()
    [v1] = await fake.embed_texts(["même texte"])
    [v2] = await fake.embed_texts(["même texte"])
    [v3] = await fake.embed_texts(["autre texte"])
    assert v1 == v2 != v3
    assert len(v1) == EMBEDDING_DIM
    norm = sum(x * x for x in v1)
    assert norm == pytest.approx(1.0, abs=1e-6)

    transcript = await fake.transcribe(b"...", "audio.wav")
    assert transcript.diarized and len(transcript.segments) == 2
