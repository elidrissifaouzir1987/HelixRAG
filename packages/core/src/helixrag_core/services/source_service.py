"""Sources vivantes — CRUD, chiffrement des secrets, synchronisation (US3, T025-T029).

Gestion complète des sources (connecteurs folder/git/gdrive) : création validée
contre le `config_schema` du connecteur, chiffrement Fernet des credentials OAuth,
suppression en cascade avec passage à `removed` des documents orphelins, et
`run_sync` incrémental (verrou anti-double-run, delta via `connector.changes`,
un IngestJob par fichier ajouté/modifié, retrait des localisations supprimées,
journalisation dans SourceRun avec statistiques).

Toutes les lectures utilisateur restent filtrées par collections (constitution VI).
Le versionnement (FR-009) est délégué au pipeline : quand un `path` déjà suivi
change, le job porte `document_id` → nouvelle version du même document.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from helixrag_core.config import Settings
from helixrag_core.connectors.base import DiscoveredItem, get_connector
from helixrag_core.connectors.gdrive import GDRIVE_SLUG
from helixrag_core.connectors.git import GIT_SLUG
from helixrag_core.db import utcnow
from helixrag_core.errors import AppError, NameTakenError, NotFoundError, SyncInProgressError
from helixrag_core.ingestion.extractors.base import is_supported
from helixrag_core.logging import get_logger
from helixrag_core.models.document import Document, DocumentLocation, DocumentStatus
from helixrag_core.models.source import (
    IngestJob,
    RunStatus,
    Source,
    SourceRun,
    SourceStatus,
)
from helixrag_core.stores.blob import BlobStore

logger = get_logger(__name__)


# ── Chiffrement des credentials (Fernet) ─────────────────────────────────────


def _fernet(settings: Settings) -> Fernet:
    if settings.fernet_key is None:
        raise AppError(
            "Chiffrement indisponible : la variable HELIXRAG_FERNET_KEY est requise "
            "pour les connecteurs à secrets (Google Drive)."
        )
    return Fernet(settings.fernet_key.get_secret_value().encode("utf-8"))


def encrypt_credentials(settings: Settings, credentials: dict[str, Any]) -> bytes:
    return _fernet(settings).encrypt(json.dumps(credentials).encode("utf-8"))


def decrypt_credentials(settings: Settings, blob: bytes) -> dict[str, Any]:
    try:
        raw = _fernet(settings).decrypt(blob)
    except InvalidToken as exc:
        raise AppError("Impossible de déchiffrer les credentials de la source.") from exc
    result: dict[str, Any] = json.loads(raw.decode("utf-8"))
    return result


# ── Validation de config contre le schéma du connecteur ──────────────────────


class SourceConfigError(AppError):
    code = "source_config_invalid"
    status = 422
    default_message = "Configuration de la source invalide"


def _validate_config(connector_slug: str, config: dict[str, Any]) -> None:
    """Validation légère : champs `required` du config_schema présents et non vides."""
    connector = get_connector(connector_slug)
    schema = connector.config_schema
    required = schema.get("required", []) if isinstance(schema, dict) else []
    missing = [
        field
        for field in required
        if not config.get(field) and config.get(field) != 0
    ]
    if missing:
        raise SourceConfigError(
            "Champs de configuration manquants : " + ", ".join(missing)
        )


# Connecteurs dont les secrets writeOnly sont chiffrés dans `credentials` dès la
# création (pas de flux d'autorisation dédié, contrairement à gdrive dont le
# client_secret sert l'échange OAuth et reste donc dans la config jusqu'aux tokens).
_SECRET_ENCRYPT_SLUGS = {"sharepoint", "confluence"}


def _secret_fields(connector_slug: str) -> list[str]:
    """Champs `writeOnly` du config_schema = secrets à chiffrer hors de la config."""
    if connector_slug not in _SECRET_ENCRYPT_SLUGS:
        return []
    schema = get_connector(connector_slug).config_schema
    props = schema.get("properties", {}) if isinstance(schema, dict) else {}
    return [
        name
        for name, spec in props.items()
        if isinstance(spec, dict) and spec.get("writeOnly")
    ]


def _extract_secrets(
    connector_slug: str, config: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Sépare (config sans secrets, secrets). Les valeurs expurgées ("••••") sont
    ignorées (elles signalent « inchangé » depuis un SourceOut relu)."""
    secrets: dict[str, Any] = {}
    cleaned = dict(config)
    for field in _secret_fields(connector_slug):
        value = cleaned.get(field)
        if value in (None, "", "••••"):
            cleaned.pop(field, None)
            continue
        secrets[field] = value
        cleaned.pop(field, None)
    return cleaned, secrets


# ── CRUD ─────────────────────────────────────────────────────────────────────


async def create_source(
    session: AsyncSession,
    *,
    connector_slug: str,
    name: str,
    collection_id: uuid.UUID,
    config: dict[str, Any] | None = None,
    schedule: str | None = None,
    settings: Settings | None = None,
) -> Source:
    get_connector(connector_slug)  # 404 si connecteur inconnu
    config = dict(config or {})
    _validate_config(connector_slug, config)
    # Les secrets writeOnly (SharePoint/Confluence) sont chiffrés dans credentials.
    config, secrets = _extract_secrets(connector_slug, config)
    credentials: bytes | None = None
    if secrets:
        if settings is None:
            raise SourceConfigError("Chiffrement indisponible pour ce connecteur.")
        credentials = encrypt_credentials(settings, secrets)
    name = name.strip()
    existing = await session.scalar(
        select(Source.id).where(
            Source.collection_id == collection_id, Source.name == name
        )
    )
    if existing is not None:
        raise NameTakenError()
    source = Source(
        connector_slug=connector_slug,
        name=name,
        collection_id=collection_id,
        config=config,
        credentials=credentials,
        schedule=schedule,
        status=SourceStatus.ACTIVE,
    )
    session.add(source)
    await session.flush()
    return source


async def update_source(
    session: AsyncSession,
    source_id: uuid.UUID,
    *,
    name: str | None = None,
    config: dict[str, Any] | None = None,
    schedule: str | None = None,
    schedule_set: bool = False,
    status: SourceStatus | None = None,
    settings: Settings | None = None,
) -> Source:
    source = await session.get(Source, source_id)
    if source is None:
        raise NotFoundError()
    if name is not None and name.strip() != source.name:
        name = name.strip()
        clash = await session.scalar(
            select(Source.id).where(
                Source.collection_id == source.collection_id,
                Source.name == name,
                Source.id != source.id,
            )
        )
        if clash is not None:
            raise NameTakenError()
        source.name = name
    if config is not None:
        merged = {**source.config, **config}
        # Un secret writeOnly déjà chiffré (credentials présents) satisfait le
        # `required` même s'il n'est plus dans la config en clair.
        placeholders: dict[str, str] = {}
        if source.credentials is not None:
            for field in _secret_fields(source.connector_slug):
                if not merged.get(field):
                    placeholders[field] = merged.get(field) or ""
                    merged[field] = "__present__"
        _validate_config(source.connector_slug, merged)
        for field in placeholders:
            merged.pop(field, None)
        merged, secrets = _extract_secrets(source.connector_slug, merged)
        if secrets:
            if settings is None:
                raise SourceConfigError("Chiffrement indisponible pour ce connecteur.")
            source.credentials = encrypt_credentials(settings, secrets)
        source.config = merged
    if schedule_set:
        source.schedule = schedule
    if status is not None:
        source.status = status
    return source


async def delete_source(session: AsyncSession, source_id: uuid.UUID) -> None:
    """Supprime la source + ses runs ; les documents restent, leurs localisations
    liées à la source disparaissent ; un document sans plus aucune localisation
    passe `removed` (FR-009).
    """
    source = await session.get(Source, source_id)
    if source is None:
        raise NotFoundError()

    affected_doc_ids = list(
        await session.scalars(
            select(DocumentLocation.document_id).where(
                DocumentLocation.source_id == source_id
            )
        )
    )
    await session.execute(
        delete(DocumentLocation).where(DocumentLocation.source_id == source_id)
    )
    await session.execute(delete(SourceRun).where(SourceRun.source_id == source_id))
    # Les IngestJob de la source ont ondelete=CASCADE ; la source part en dernier.
    await session.delete(source)
    await session.flush()

    await _remove_orphan_documents(session, affected_doc_ids)


async def _remove_orphan_documents(
    session: AsyncSession, document_ids: list[uuid.UUID]
) -> None:
    for doc_id in set(document_ids):
        remaining = await session.scalar(
            select(func.count(DocumentLocation.id)).where(
                DocumentLocation.document_id == doc_id
            )
        )
        if not remaining:
            doc = await session.get(Document, doc_id)
            if doc is not None:
                doc.status = DocumentStatus.REMOVED


# ── Synchronisation ──────────────────────────────────────────────────────────


def _runtime_config(source: Source, settings: Settings) -> dict[str, Any]:
    """Config enrichie pour l'exécution du connecteur (source_id, credentials,
    bornes issues des Settings pour le crawler)."""
    config = dict(source.config)
    config["_source_id"] = str(source.id)
    config["_crawler_max_pages"] = settings.crawler_max_pages
    config["_crawler_fetch_timeout_s"] = settings.crawler_fetch_timeout_s
    if source.credentials is not None:
        config["_credentials"] = decrypt_credentials(settings, source.credentials)
    return config


async def start_run(session: AsyncSession, source_id: uuid.UUID) -> SourceRun:
    """Crée le SourceRun `running` après le verrou anti-double-run (SyncInProgressError)."""
    source = await session.get(Source, source_id)
    if source is None:
        raise NotFoundError()
    active = await session.scalar(
        select(SourceRun.id).where(
            SourceRun.source_id == source_id, SourceRun.status == RunStatus.RUNNING
        )
    )
    if active is not None:
        raise SyncInProgressError()
    run = SourceRun(
        source_id=source_id, started_at=utcnow(), status=RunStatus.RUNNING, stats={}
    )
    session.add(run)
    await session.flush()
    return run


async def run_sync(
    run_id: uuid.UUID,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    blob_store: BlobStore,
    settings: Settings,
    queue: Any,
    job_name: str = "ingest_document",
) -> None:
    """Exécute une synchronisation incrémentale (delta connector.changes).

    Le SourceRun `running` doit déjà exister (start_run). Un IngestJob est créé et
    enfilé par fichier ajouté/modifié ; les fichiers supprimés retirent leur
    localisation (→ document `removed` s'il n'en a plus). À la fin : SourceRun
    `success` + curseur persisté ; toute erreur → SourceRun `error`, source `error`.
    """
    async with session_factory() as session:
        run = await session.get(SourceRun, run_id)
        if run is None:
            return
        source = await session.get(Source, run.source_id)
        if source is None:
            return
        source_id = source.id
        collection_id = source.collection_id
        connector_slug = source.connector_slug
        cursor = source.cursor
        runtime_config = _runtime_config(source, settings)

    connector = get_connector(connector_slug)
    stats = {"discovered": 0, "ingested": 0, "unchanged": 0, "removed": 0, "failed": 0}

    try:
        items, new_cursor = await connector.changes(runtime_config, cursor)
        stats["discovered"] = len(items)

        enqueue: list[uuid.UUID] = []
        async with session_factory() as session:
            for item in items:
                if item.meta.get("deleted"):
                    removed = await _handle_deletion(session, source_id, item.path)
                    stats["removed"] += removed
                    continue
                if not is_supported(item.path):
                    stats["unchanged"] += 1
                    continue
                job_id = await _enqueue_item(
                    session, blob_store, source_id, collection_id, item
                )
                if job_id is None:
                    stats["unchanged"] += 1
                else:
                    enqueue.append(job_id)
                    stats["ingested"] += 1
            await session.commit()

        for job_id in enqueue:
            await queue.enqueue(job_name, job_id=job_id)

        async with session_factory() as session:
            run = await session.get(SourceRun, run_id)
            source = await session.get(Source, source_id)
            if run is not None:
                run.status = RunStatus.SUCCESS
                run.finished_at = utcnow()
                run.stats = stats
            if source is not None:
                source.cursor = new_cursor
                if source.status == SourceStatus.ERROR:
                    source.status = SourceStatus.ACTIVE
            await session.commit()
        logger.info("source_sync_done", source_id=str(source_id), stats=stats)
    except Exception as exc:
        logger.warning("source_sync_failed", source_id=str(source_id), error=str(exc))
        async with session_factory() as session:
            run = await session.get(SourceRun, run_id)
            source = await session.get(Source, source_id)
            if run is not None:
                run.status = RunStatus.ERROR
                run.finished_at = utcnow()
                run.error = str(exc)[:2000]
                run.stats = stats
            if source is not None:
                source.status = SourceStatus.ERROR
            await session.commit()


async def _enqueue_item(
    session: AsyncSession,
    blob_store: BlobStore,
    source_id: uuid.UUID,
    collection_id: uuid.UUID,
    item: DiscoveredItem,
) -> uuid.UUID | None:
    """Crée un IngestJob pour un item ajouté/modifié. Retourne None si inchangé
    (même contenu déjà à cette localisation → rien à faire).

    Si le `path` est déjà suivi et pointe vers un document, le job porte
    `document_id` pour déclencher un versionnement côté pipeline (FR-009).
    """
    import hashlib

    content_hash = hashlib.sha256(item.data).hexdigest()
    location = await session.scalar(
        select(DocumentLocation).where(
            DocumentLocation.source_id == source_id,
            DocumentLocation.path == item.path,
        )
    )
    document_id: uuid.UUID | None = None
    if location is not None:
        document = await session.get(Document, location.document_id)
        if document is not None:
            if document.content_hash == content_hash:
                # Contenu inchangé à cette localisation : ne rien retraiter.
                location.last_seen_at = utcnow()
                return None
            # Path connu, contenu différent → re-version de CE document.
            document_id = document.id

    blob_key = await blob_store.put(item.data)
    job = IngestJob(
        document_id=document_id,
        source_id=source_id,
        collection_id=collection_id,
        filename=item.path,
        blob_key=blob_key,
    )
    session.add(job)
    await session.flush()
    return job.id


async def _handle_deletion(
    session: AsyncSession, source_id: uuid.UUID, path: str
) -> int:
    """Retire la localisation (source_id, path) ; le document sans plus aucune
    localisation passe `removed`. Retourne 1 si une localisation a été retirée.
    """
    location = await session.scalar(
        select(DocumentLocation).where(
            DocumentLocation.source_id == source_id, DocumentLocation.path == path
        )
    )
    if location is None:
        return 0
    document_id = location.document_id
    await session.delete(location)
    await session.flush()
    await _remove_orphan_documents(session, [document_id])
    return 1


# ── OAuth Google Drive ───────────────────────────────────────────────────────


async def store_gdrive_tokens(
    session: AsyncSession, settings: Settings, source_id: uuid.UUID, code: str
) -> Source:
    """Échange le code OAuth et stocke les tokens chiffrés (T028)."""
    from helixrag_core.connectors.gdrive import exchange_code

    source = await session.get(Source, source_id)
    if source is None:
        raise NotFoundError()
    if source.connector_slug != GDRIVE_SLUG:
        raise SourceConfigError("Cette source n'est pas un connecteur Google Drive.")
    tokens = exchange_code(source.config, code)
    source.credentials = encrypt_credentials(settings, tokens)
    return source


def cursor_summary(source: Source) -> str | None:
    """Résumé lisible du curseur (SHA court git, nb fichiers folder…)."""
    if source.connector_slug == GIT_SLUG:
        from helixrag_core.connectors.git import GitConnector

        return GitConnector.cursor_summary(source.cursor)
    if source.connector_slug == GDRIVE_SLUG:
        from helixrag_core.connectors.gdrive import GDriveConnector

        return GDriveConnector.cursor_summary(source.cursor)
    if source.connector_slug == "crawler":
        from helixrag_core.connectors.crawler import CrawlerConnector

        return CrawlerConnector.cursor_summary(source.cursor)
    if source.connector_slug == "rss":
        from helixrag_core.connectors.rss import RSSConnector

        return RSSConnector.cursor_summary(source.cursor)
    if source.connector_slug == "sharepoint":
        from helixrag_core.connectors.sharepoint import SharePointConnector

        return SharePointConnector.cursor_summary(source.cursor)
    if source.connector_slug == "confluence":
        from helixrag_core.connectors.confluence import ConfluenceConnector

        return ConfluenceConnector.cursor_summary(source.cursor)
    from helixrag_core.connectors.folder import FolderConnector

    if source.connector_slug == FolderConnector.slug:
        return FolderConnector.cursor_summary(source.cursor)
    return None
