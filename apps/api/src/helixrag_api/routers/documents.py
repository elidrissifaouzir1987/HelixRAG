"""Bibliothèque — GET /documents, /documents/{id}, /documents/{id}/chunks (T017).

Visibilité par collections en REQUÊTE (SC-007) ; détail 404 si non visible ;
chunks paginés, doublons exclus, entités vides pour l'instant (posées en US4).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Query

from helixrag_api.deps import CurrentUserDep, SessionDep
from helixrag_api.schemas import (
    ChunkListOut,
    ChunkOut,
    CollectionRefOut,
    DocumentDetailOut,
    DocumentListOut,
    DocumentOut,
    LocationOut,
    VersionOut,
)
from helixrag_core.models.document import Chunk, DocType, DocumentStatus
from helixrag_core.services import ingestion_service
from helixrag_core.services.ingestion_service import DocumentRow

router = APIRouter(prefix="/documents", tags=["documents"])


def _row_to_out(row: DocumentRow) -> DocumentOut:
    return DocumentOut(
        id=row.document.id,
        title=row.document.title,
        doc_type=row.document.doc_type,
        status=row.document.status,
        collection=CollectionRefOut(id=row.collection_id, name=row.collection_name),
        locations_count=row.locations_count,
        current_version_no=row.current_version_no,
        created_at=row.document.created_at,
        updated_at=row.document.updated_at,
    )


@router.get("")
async def list_documents(
    session: SessionDep,
    user: CurrentUserDep,
    doc_type: DocType | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    source_id: uuid.UUID | None = None,
    collection_id: uuid.UUID | None = None,
    status: DocumentStatus | None = None,
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> DocumentListOut:
    rows, total = await ingestion_service.list_documents(
        session, user, doc_type=doc_type, source_id=source_id,
        collection_id=collection_id, status=status, q=q,
        created_from=created_from, created_to=created_to, limit=limit, offset=offset,
    )
    return DocumentListOut(items=[_row_to_out(row) for row in rows], total=total)


@router.get("/{document_id}")
async def get_document(
    document_id: uuid.UUID, session: SessionDep, user: CurrentUserDep
) -> DocumentDetailOut:
    document = await ingestion_service.get_visible_document(session, user, document_id)
    collection_id, collection_name = await ingestion_service.collection_of_document(
        session, document_id
    )
    locations = await ingestion_service.list_locations(session, document_id)
    versions = await ingestion_service.list_versions(session, document_id)
    current_no = next((v.version_no for v in versions if v.is_current), None)

    return DocumentDetailOut(
        id=document.id,
        title=document.title,
        doc_type=document.doc_type,
        status=document.status,
        collection=CollectionRefOut(id=collection_id, name=collection_name),
        locations_count=len(locations),
        current_version_no=current_no,
        created_at=document.created_at,
        updated_at=document.updated_at,
        meta=document.meta,
        locations=[
            LocationOut(
                source_name=loc.source_name,
                connector_slug=loc.connector_slug,
                path=loc.path,
                last_seen_at=loc.last_seen_at,
            )
            for loc in locations
        ],
        versions=[
            VersionOut(
                version_no=v.version_no,
                created_at=v.created_at,
                is_current=v.is_current,
                content_hash=v.content_hash,
            )
            for v in versions
        ],
    )


@router.get("/{document_id}/chunks")
async def list_chunks(
    document_id: uuid.UUID,
    session: SessionDep,
    user: CurrentUserDep,
    version_no: int | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> ChunkListOut:
    # Visibilité d'abord (404 si le document n'appartient pas aux collections du user).
    await ingestion_service.get_visible_document(session, user, document_id)
    chunks, total = await ingestion_service.list_chunks(
        session, document_id, version_no=version_no, limit=limit, offset=offset
    )
    return ChunkListOut(items=[_chunk_out(chunk) for chunk in chunks], total=total)


def _chunk_out(chunk: Chunk) -> ChunkOut:
    return ChunkOut(
        id=chunk.id,
        position=chunk.position,
        kind=chunk.kind,
        text=chunk.text,
        section_path=chunk.section_path,
        page=chunk.page,
        t0=chunk.t0,
        t1=chunk.t1,
        lang=chunk.lang,
        summary=chunk.summary,
        entities=[],  # US4 : entités nommées
        is_duplicate=chunk.duplicate_of is not None,
    )
