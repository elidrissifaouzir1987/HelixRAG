"""Extraction rétroactive d'entités (T007, FR-010, US4, SC-006).

Job `entities_extract` : pour chaque document dont la version courante n'est PAS
encore marquée `extracted_meta['entities_enriched']`, on extrait des entités et on
peuple le graphe (Entity / ChunkEntity / GraphEdge co_occurs + mentions), EXACTEMENT
comme l'enricher 002. Avec un LLM configuré → enricher LLM (types fiables) ; sans
LLM → heuristique locale (`heuristics.extract_entities`, type OTHER). La version est
ensuite marquée pour l'idempotence : relancer ne retraite AUCUN document déjà enrichi.

Réutilise la file d'ingestion (`IngestJob`, un job par périmètre) pour la
progression et le verrou anti-double-run : deux extractions simultanées sur le même
périmètre → la seconde est refusée (comme les syncs, edge case spec).
"""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from helixrag_core.config import Settings
from helixrag_core.ingestion.chunker import ChunkDraft
from helixrag_core.ingestion.enricher import (
    _link_entity_to_chunk,
    _upsert_edge,
    _upsert_entity,
    enrich_chunks,
)
from helixrag_core.llm.provider import (
    LLMUnavailableError,
    build_enrichment_provider,
)
from helixrag_core.logging import get_logger
from helixrag_core.models.document import (
    Chunk,
    ChunkKind,
    Document,
    DocumentLocation,
    DocumentStatus,
    DocumentVersion,
)
from helixrag_core.models.source import IngestJob, JobStatus, Source

logger = get_logger(__name__)

EXTRACT_JOB_NAME = "entities_extract"
_ENRICHED_FLAG = "entities_enriched"
# filename technique du job d'extraction (visible dans la file d'ingestion).
_JOB_FILENAME = "[extraction d'entités]"


async def _pending_extract_job(
    session: AsyncSession, collection_id: uuid.UUID | None
) -> IngestJob | None:
    """Job d'extraction non terminé sur le même périmètre (verrou anti-double-run)."""
    query = select(IngestJob).where(
        IngestJob.filename == _JOB_FILENAME,
        IngestJob.status.in_([JobStatus.PENDING, JobStatus.RUNNING]),
    )
    if collection_id is not None:
        query = query.where(IngestJob.collection_id == collection_id)
    job: IngestJob | None = await session.scalar(query.limit(1))
    return job


async def _target_collection_ids(
    session: AsyncSession, collection_id: uuid.UUID | None
) -> list[uuid.UUID]:
    if collection_id is not None:
        return [collection_id]
    rows = await session.scalars(select(Source.collection_id).distinct())
    return list(rows)


async def _any_source_of_collection(
    session: AsyncSession, collection_id: uuid.UUID
) -> uuid.UUID | None:
    source_id: uuid.UUID | None = await session.scalar(
        select(Source.id).where(Source.collection_id == collection_id).limit(1)
    )
    return source_id


async def create_extract_jobs(
    session: AsyncSession, *, collection_id: uuid.UUID | None, force: bool = False
) -> list[IngestJob]:
    """Crée un job `entities_extract` par collection ciblée (verrou par périmètre).

    Ne commite pas (l'appelant contrôle la transaction). Lève
    `ExtractionInProgressError` si un job d'extraction est déjà en cours sur le
    périmètre. Retourne les jobs créés (à enfiler par l'appelant).
    """
    from helixrag_core.errors import ExtractionInProgressError

    if await _pending_extract_job(session, collection_id) is not None:
        raise ExtractionInProgressError()

    jobs: list[IngestJob] = []
    for cid in await _target_collection_ids(session, collection_id):
        source_id = await _any_source_of_collection(session, cid)
        if source_id is None:
            continue
        job = IngestJob(
            source_id=source_id,
            collection_id=cid,
            filename=_JOB_FILENAME,
            # Sentinel : blob_key inutilisé pour ce type de job — "force" y encode la
            # demande de ré-extraction (ignorer le marqueur entities_enriched).
            blob_key="force" if force else None,
            status=JobStatus.PENDING,
        )
        session.add(job)
        jobs.append(job)
    await session.flush()
    return jobs


async def _documents_needing_extraction(
    session: AsyncSession, collection_id: uuid.UUID, *, force: bool = False
) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """(document_id, current_version_id) des documents actifs de la collection dont
    la version courante n'est pas encore marquée enrichie."""
    rows = (
        await session.execute(
            select(Document.id, DocumentVersion.id, DocumentVersion.extracted_meta)
            .join(DocumentVersion, DocumentVersion.document_id == Document.id)
            .join(DocumentLocation, DocumentLocation.document_id == Document.id)
            .join(Source, DocumentLocation.source_id == Source.id)
            .where(
                Source.collection_id == collection_id,
                DocumentVersion.is_current.is_(True),
                Document.status == DocumentStatus.ACTIVE,
            )
            .distinct()
        )
    ).all()
    out: list[tuple[uuid.UUID, uuid.UUID]] = []
    seen: set[uuid.UUID] = set()
    for doc_id, version_id, meta in rows:
        if version_id in seen:
            continue
        seen.add(version_id)
        if not force and (meta or {}).get(_ENRICHED_FLAG):
            continue
        out.append((doc_id, version_id))
    return out


async def _heuristic_enrich_version(
    session: AsyncSession, *, document_id: uuid.UUID, version_id: uuid.UUID
) -> None:
    """Extraction locale sans LLM : entités OTHER, mentions, co_occurs, mentions→doc.

    Pose les mêmes arêtes/mentions que l'enricher LLM (via ses helpers upsert) pour
    que le graphe soit homogène. Traite chaque chunk textuel servi de la version.
    """
    from helixrag_core.graph.heuristics import extract_entities

    chunks = list(
        await session.scalars(
            select(Chunk)
            .where(
                Chunk.version_id == version_id,
                Chunk.duplicate_of.is_(None),
                Chunk.kind.in_([ChunkKind.TEXT, ChunkKind.TABLE]),
            )
            .order_by(Chunk.position)
        )
    )
    for chunk in chunks:
        candidates = extract_entities(chunk.text)
        entity_ids: list[uuid.UUID] = []
        for cand in candidates:
            entity = await _upsert_entity(session, name=cand.name, kind=cand.kind)
            await _link_entity_to_chunk(session, chunk_id=chunk.id, entity_id=entity.id)
            entity_ids.append(entity.id)
            await _upsert_edge(
                session,
                src_kind="entity", src_id=entity.id,
                dst_kind="document", dst_id=document_id,
                relation="mentions", evidence_chunk_id=chunk.id,
            )
        unique_ids = list(dict.fromkeys(entity_ids))
        for i in range(len(unique_ids)):
            for j in range(i + 1, len(unique_ids)):
                a, b = sorted((unique_ids[i], unique_ids[j]), key=str)
                await _upsert_edge(
                    session,
                    src_kind="entity", src_id=a,
                    dst_kind="entity", dst_id=b,
                    relation="co_occurs", evidence_chunk_id=chunk.id,
                )


async def _mark_enriched(session: AsyncSession, version_id: uuid.UUID) -> None:
    version = await session.get(DocumentVersion, version_id)
    if version is not None:
        meta = dict(version.extracted_meta or {})
        meta[_ENRICHED_FLAG] = True
        version.extracted_meta = meta


async def run_extract_job(
    job_id: uuid.UUID,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    """Handler du job `entities_extract` ; ne lève jamais (comme l'ingestion).

    Idempotent : ne retraite aucun document déjà marqué enrichi. Progression
    commitée au fil de l'eau ; chaque document est enrichi dans sa propre
    transaction (un échec isolé ne perd pas tout le lot).
    """
    async with session_factory() as session:
        job = await session.get(IngestJob, job_id)
        if job is None:
            logger.warning("extract_job_missing", job_id=str(job_id))
            return
        collection_id = job.collection_id
        force = job.blob_key == "force"
        job.status = JobStatus.RUNNING
        job.stage = "extract"
        job.progress = 0.0
        job.error = None
        await session.commit()

    try:
        async with session_factory() as session:
            targets = await _documents_needing_extraction(
                session, collection_id, force=force
            )

        provider = build_enrichment_provider(settings)
        total = len(targets) or 1
        for index, (document_id, version_id) in enumerate(targets):
            async with session_factory() as session:
                if provider is not None:
                    try:
                        await _llm_enrich_version(
                            session, provider,
                            version_id=version_id, collection_id=collection_id,
                        )
                    except LLMUnavailableError:
                        # LLM tombé : repli heuristique (l'extraction aboutit, FR-010).
                        await _heuristic_enrich_version(
                            session, document_id=document_id, version_id=version_id
                        )
                else:
                    await _heuristic_enrich_version(
                        session, document_id=document_id, version_id=version_id
                    )
                await _mark_enriched(session, version_id)
                await session.commit()

            async with session_factory() as session:
                job = await session.get(IngestJob, job_id)
                if job is not None:
                    job.progress = (index + 1) / total
                    await session.commit()

        async with session_factory() as session:
            job = await session.get(IngestJob, job_id)
            if job is not None:
                job.status = JobStatus.DONE
                job.stage = "extract"
                job.progress = 1.0
                await session.commit()
        logger.info(
            "extract_done", job_id=str(job_id), documents=len(targets),
            mode="llm" if provider is not None else "heuristic",
        )
    except Exception as exc:  # jamais fatal pour la file
        logger.exception("extract_failed", job_id=str(job_id))
        async with session_factory() as session:
            job = await session.get(IngestJob, job_id)
            if job is not None:
                job.status = JobStatus.FAILED
                job.error = f"Échec de l'extraction : {exc}"[:2000]
                await session.commit()


async def _llm_enrich_version(
    session: AsyncSession,
    provider: object,
    *,
    version_id: uuid.UUID,
    collection_id: uuid.UUID,
) -> None:
    """Enrichissement LLM d'une version via l'enricher 002 (drafts reconstruits)."""
    from helixrag_core.llm.provider import LLMProvider

    chunks = list(
        await session.scalars(
            select(Chunk)
            .where(Chunk.version_id == version_id, Chunk.duplicate_of.is_(None))
            .order_by(Chunk.position)
        )
    )
    if not chunks:
        return
    drafts = [
        ChunkDraft(
            text=c.text, kind=c.kind, section_path=list(c.section_path or []),
            page=c.page, t0=c.t0, t1=c.t1, lang=c.lang,
        )
        for c in chunks
    ]
    chunk_ids = [c.id for c in chunks]
    assert isinstance(provider, LLMProvider)
    await enrich_chunks(
        session, provider,
        drafts=drafts, chunk_ids=chunk_ids, collection_id=collection_id,
    )


async def has_any_entities(session: AsyncSession) -> bool:
    """True si le graphe porte au moins une entité (état non vide)."""
    from helixrag_core.models.entity import Entity

    count = await session.scalar(select(func.count()).select_from(Entity))
    return bool(count)
