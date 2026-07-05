"""Pipeline d'ingestion d'un document (T015, FR-002/FR-005/FR-008/SC-008).

Signature FIGÉE (apps/workers + LocalJobQueue) :
`run_ingest_job(job_id, *, session_factory, ml, blob_store, settings)`.

Étapes fetch → extract → chunk → index, avec mise à jour du `stage`/`progress` du
JOB commitée au fil de l'eau (pour la file, FR-002). L'écriture du DOCUMENT (version
+ chunks) est en revanche tout-ou-rien dans UNE transaction (FR-005). Dédup exacte
par sha256 (FR-008) : contenu déjà connu → nouvelle localisation seulement, aucune
nouvelle version. Toute erreur → job `failed` avec cause lisible ; aucune exception
ne remonte (la file ne perd jamais un worker).

Versionnement (FR-009 / T029) : quand un fichier suivi est MODIFIÉ à la source
(même `path`, contenu différent), le job porte `document_id` = le document à
re-versionner. Le pipeline crée alors une nouvelle `DocumentVersion` (version_no+1,
is_current bascule) de CE document au lieu d'un document séparé — l'ancienne version
reste consultable, seule la dernière est servie. La détection du « path déjà connu »
est faite en amont par le service de synchronisation (source_service).
"""

from __future__ import annotations

import hashlib
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from helixrag_core.config import Settings
from helixrag_core.db import utcnow
from helixrag_core.errors import AppError
from helixrag_core.ingestion import indexer
from helixrag_core.ingestion.chunker import chunk_ir
from helixrag_core.ingestion.extractors.base import doc_type_for, get_extractor
from helixrag_core.ir import DocumentIR, Heading
from helixrag_core.logging import get_logger
from helixrag_core.ml.client import MLClientError, MLClientProtocol
from helixrag_core.models.document import (
    Document,
    DocumentLocation,
    DocumentStatus,
    DocumentVersion,
)
from helixrag_core.models.source import IngestJob, JobStatus
from helixrag_core.stores.blob import BlobStore

logger = get_logger(__name__)

_MAX_ERROR_LEN = 2000
_ML_UNAVAILABLE_MSG = (
    "Service d'analyse indisponible : le travail sera relancé automatiquement "
    "(réessayez)."
)


def _first_heading(ir: DocumentIR) -> str | None:
    """Premier titre de niveau 1 (puis n'importe quel titre) — repli de titre."""
    headings = [b for b in ir.blocks if isinstance(b, Heading)]
    for block in headings:
        if block.level == 1:
            return block.text
    return headings[0].text if headings else None


async def _set_stage(
    session_factory: async_sessionmaker[AsyncSession],
    job_id: uuid.UUID,
    *,
    stage: str,
    progress: float,
) -> None:
    """Commit isolé de la progression du JOB (pas du document)."""
    async with session_factory() as session:
        job = await session.get(IngestJob, job_id)
        if job is not None:
            job.stage = stage
            job.progress = progress
            await session.commit()


async def _fail_job(
    session_factory: async_sessionmaker[AsyncSession],
    job_id: uuid.UUID,
    message: str,
) -> None:
    async with session_factory() as session:
        job = await session.get(IngestJob, job_id)
        if job is not None:
            job.status = JobStatus.FAILED
            job.error = message[:_MAX_ERROR_LEN]
            await session.commit()


async def run_ingest_job(
    job_id: uuid.UUID,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    ml: MLClientProtocol,
    blob_store: BlobStore,
    settings: Settings,
) -> None:
    """Traite un IngestJob de bout en bout ; ne lève jamais."""
    try:
        await _run(
            job_id,
            session_factory=session_factory,
            ml=ml,
            blob_store=blob_store,
            settings=settings,
        )
    except MLClientError:
        logger.warning("ingest_ml_unavailable", job_id=str(job_id))
        await _fail_job(session_factory, job_id, _ML_UNAVAILABLE_MSG)
    except AppError as exc:
        logger.warning("ingest_failed", job_id=str(job_id), reason=exc.message)
        await _fail_job(session_factory, job_id, exc.message)
    except Exception as exc:
        logger.exception("ingest_unexpected_error", job_id=str(job_id))
        await _fail_job(session_factory, job_id, f"Échec de l'ingestion : {exc}")


async def _run(
    job_id: uuid.UUID,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    ml: MLClientProtocol,
    blob_store: BlobStore,
    settings: Settings,
) -> None:
    # ── Charge le job et passe running ──
    async with session_factory() as session:
        job = await session.get(IngestJob, job_id)
        if job is None:
            logger.warning("ingest_job_missing", job_id=str(job_id))
            return
        if job.blob_key is None:
            raise AppError("Aucun contenu à ingérer pour ce travail.")
        job.status = JobStatus.RUNNING
        job.stage = "fetch"
        job.progress = 0.0
        job.error = None
        filename = job.filename
        blob_key = job.blob_key
        source_id = job.source_id
        collection_id = job.collection_id
        # Re-version explicite : le sync a repéré un `path` déjà suivi dont le
        # contenu a changé et a posé document_id sur le job (FR-009 / T029).
        reversion_document_id = job.document_id
        await session.commit()

    # ── fetch : récupère les octets bruts ──
    data = await blob_store.get(blob_key)
    content_hash = hashlib.sha256(data).hexdigest()
    await _set_stage(session_factory, job_id, stage="extract", progress=0.2)

    # ── extract : IR via l'extracteur adapté (office → ML, text → pur Python) ──
    extractor = get_extractor(filename)
    ir = await extractor.extract(data, filename, ml=ml)
    doc_type = doc_type_for(filename)
    title = (ir.metadata.title or _first_heading(ir) or filename)[:300]

    await _set_stage(session_factory, job_id, stage="chunk", progress=0.5)

    # ── chunk ──
    drafts = chunk_ir(ir)

    await _set_stage(session_factory, job_id, stage="index", progress=0.7)

    # ── dédup exacte / re-version + index (tout-ou-rien) ──
    async with session_factory() as session:
        now = utcnow()

        # Re-version (FR-009 / T029) : le sync a désigné le document à faire évoluer.
        if reversion_document_id is not None:
            target = await session.get(Document, reversion_document_id)
            if target is not None and target.content_hash != content_hash:
                await _add_version(
                    session, ml, document=target, ir=ir, drafts=drafts,
                    content_hash=content_hash, blob_key=blob_key, title=title,
                    collection_id=collection_id, settings=settings,
                )
                target.status = DocumentStatus.ACTIVE  # ré-activé s'il était removed
                await _upsert_location(session, target.id, source_id, filename, now)
                await _finish_job(session, job_id, document_id=target.id)
                await session.commit()
                logger.info(
                    "ingest_reversion", job_id=str(job_id), document_id=str(target.id)
                )
                return
            # Contenu identique OU document disparu : retombe sur le flux standard.

        existing = await session.scalar(
            select(Document).where(Document.content_hash == content_hash)
        )
        if existing is not None:
            # Contenu déjà connu (FR-008) : nouvelle localisation seulement.
            existing.status = DocumentStatus.ACTIVE
            await _upsert_location(session, existing.id, source_id, filename, now)
            await _finish_job(session, job_id, document_id=existing.id)
            await session.commit()
            logger.info("ingest_dedup_hit", job_id=str(job_id), document_id=str(existing.id))
            return

        document = Document(
            content_hash=content_hash,
            title=title,
            doc_type=doc_type,
            meta=_document_meta(ir),
            status=DocumentStatus.ACTIVE,
        )
        session.add(document)
        await session.flush()

        version = DocumentVersion(
            document_id=document.id,
            version_no=1,
            content_hash=content_hash,
            blob_key=blob_key,
            is_current=False,  # basculé à True par l'indexer après les chunks
            extracted_meta=_extracted_meta(ir),
        )
        session.add(version)
        await session.flush()

        # Un échec d'embedding ici lève MLClientError → rollback global (0 chunk/version).
        await indexer.index_version(
            session, ml, document_id=document.id, version=version, drafts=drafts,
            collection_id=collection_id, settings=settings,
        )

        # Enrichissement LLM optionnel (FR-007/T033) : jamais bloquant.
        await _maybe_enrich(
            session, version=version, drafts=drafts,
            collection_id=collection_id, settings=settings,
        )

        await _upsert_location(session, document.id, source_id, filename, now)
        await _finish_job(session, job_id, document_id=document.id)
        await session.commit()
        logger.info(
            "ingest_done",
            job_id=str(job_id),
            document_id=str(document.id),
            chunks=len(drafts),
        )


async def _upsert_location(
    session: AsyncSession,
    document_id: uuid.UUID,
    source_id: uuid.UUID,
    path: str,
    now: Any,
) -> None:
    """Localisation unique (source_id, path) : crée ou rafraîchit last_seen_at."""
    location = await session.scalar(
        select(DocumentLocation).where(
            DocumentLocation.source_id == source_id,
            DocumentLocation.path == path,
        )
    )
    if location is None:
        session.add(
            DocumentLocation(
                document_id=document_id,
                source_id=source_id,
                path=path,
                first_seen_at=now,
                last_seen_at=now,
            )
        )
    else:
        location.document_id = document_id
        location.last_seen_at = now


async def _add_version(
    session: AsyncSession,
    ml: MLClientProtocol,
    *,
    document: Document,
    ir: DocumentIR,
    drafts: Any,
    content_hash: str,
    blob_key: str,
    title: str,
    collection_id: uuid.UUID,
    settings: Settings,
) -> DocumentVersion:
    """Nouvelle version d'un document existant (FR-009) : version_no+1, is_current bascule.

    `documents.content_hash` porte le hash de la version COURANTE (unique) : on le met
    à jour pour que la dédup exacte et la détection de re-version restent cohérentes.
    """
    from helixrag_core.ingestion.indexer import current_version_no

    next_no = await current_version_no(session, document.id) + 1
    version = DocumentVersion(
        document_id=document.id,
        version_no=next_no,
        content_hash=content_hash,
        blob_key=blob_key,
        is_current=False,  # basculé par index_version après les chunks
        extracted_meta=_extracted_meta(ir),
    )
    session.add(version)
    await session.flush()
    await indexer.index_version(
        session, ml, document_id=document.id, version=version, drafts=drafts,
        collection_id=collection_id, settings=settings,
    )
    await _maybe_enrich(
        session, version=version, drafts=drafts,
        collection_id=collection_id, settings=settings,
    )
    # La version courante définit l'identité de contenu servie.
    document.content_hash = content_hash
    document.title = title
    document.meta = _document_meta(ir)
    return version


async def _maybe_enrich(
    session: AsyncSession,
    *,
    version: DocumentVersion,
    drafts: Any,
    collection_id: uuid.UUID,
    settings: Settings,
) -> None:
    """Enrichissement LLM optionnel (FR-007/T033) — JAMAIS bloquant.

    Activé seulement si `settings.enrichment_llm` est configuré ET le provider est
    joignable. Toute indisponibilité (LLMUnavailableError) est absorbée : un
    marqueur est posé dans `extracted_meta` et l'ingestion continue sans
    enrichissement.
    """
    from helixrag_core.ingestion.enricher import enrich_chunks
    from helixrag_core.llm.provider import (
        LLMUnavailableError,
        build_enrichment_provider,
    )
    from helixrag_core.models.document import Chunk

    provider = build_enrichment_provider(settings)
    if provider is None:
        return  # aucun LLM configuré → ingestion inchangée (FR-007)

    chunk_ids = [
        c.id
        for c in await session.scalars(
            select(Chunk)
            .where(Chunk.version_id == version.id)
            .order_by(Chunk.position)
        )
    ]
    try:
        await enrich_chunks(
            session,
            provider,
            drafts=drafts,
            chunk_ids=chunk_ids,
            collection_id=collection_id,
        )
    except LLMUnavailableError as exc:
        # Non bloquant : marqueur dans extracted_meta + log, ingestion poursuivie.
        meta = dict(version.extracted_meta or {})
        meta["enrichment_skipped"] = "llm_unavailable"
        version.extracted_meta = meta
        logger.warning("enrich_unavailable", reason=str(exc))


async def _finish_job(
    session: AsyncSession, job_id: uuid.UUID, *, document_id: uuid.UUID
) -> None:
    job = await session.get(IngestJob, job_id)
    if job is not None:
        job.status = JobStatus.DONE
        job.stage = "index"
        job.progress = 1.0
        job.error = None
        job.document_id = document_id


def _document_meta(ir: Any) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    md = ir.metadata
    for key in ("author", "created", "modified", "language", "mime_type"):
        value = getattr(md, key, None)
        if value is not None:
            meta[key] = value
    if md.extra:
        meta.update(md.extra)
    if ir.warnings:
        meta["warnings"] = list(ir.warnings)
    return meta


def _extracted_meta(ir: Any) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    md = ir.metadata
    if md.page_count is not None:
        meta["page_count"] = md.page_count
    if md.duration_seconds is not None:
        meta["duration_seconds"] = md.duration_seconds
    meta["block_count"] = len(ir.blocks)
    return meta
