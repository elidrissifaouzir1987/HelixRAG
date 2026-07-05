"""Viewer ancré (US1/US4) : blob brut sécurisé + transcript (permissions SC-005).

Le blob est servi INLINE avec un Content-Type sûr ; jamais de chemin disque exposé.
La permission est vérifiée via `get_visible_document` (404 si hors collections de
l'utilisateur). Le transcript renvoie les segments AV ordonnés avec leur chunk_id.
"""

from __future__ import annotations

import mimetypes
import uuid

from fastapi import APIRouter, Request, Response
from sqlalchemy import select

from helixrag_api.deps import CurrentUserDep, SessionDep
from helixrag_api.schemas import TranscriptOut, TranscriptSegmentApiOut
from helixrag_core.errors import NotFoundError
from helixrag_core.models.document import Chunk, ChunkKind, DocumentVersion
from helixrag_core.services import ingestion_service

router = APIRouter(prefix="/documents", tags=["viewer"])

# Content-Type autorisés à être servis inline ; sinon octet-stream + attachment.
_SAFE_INLINE = {
    "application/pdf",
    "text/plain",
    "text/markdown",
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
    "audio/mpeg",
    "audio/wav",
    "video/mp4",
}


async def _resolve_version(
    session: SessionDep, document_id: uuid.UUID, version_no: int
) -> DocumentVersion:
    version = await session.scalar(
        select(DocumentVersion).where(
            DocumentVersion.document_id == document_id,
            DocumentVersion.version_no == version_no,
        )
    )
    if version is None:
        raise NotFoundError()
    return version


@router.get("/{document_id}/versions/{version_no}/blob")
async def get_blob(
    document_id: uuid.UUID,
    version_no: int,
    request: Request,
    session: SessionDep,
    user: CurrentUserDep,
) -> Response:
    # Permission d'abord (404 si le document n'est pas dans les collections du user).
    document = await ingestion_service.get_visible_document(session, user, document_id)
    version = await _resolve_version(session, document_id, version_no)
    blob_store = request.app.state.blob_store
    if not await blob_store.exists(version.blob_key):
        raise NotFoundError()
    data = await blob_store.get(version.blob_key)

    guessed, _ = mimetypes.guess_type(document.title)
    content_type = guessed or "application/octet-stream"
    if content_type in _SAFE_INLINE:
        disposition = "inline"
    else:
        content_type = "application/octet-stream"
        disposition = "attachment"
    return Response(
        content=data,
        media_type=content_type,
        headers={"Content-Disposition": f'{disposition}; filename="{document.title}"'},
    )


@router.get("/{document_id}/versions/{version_no}/transcript")
async def get_transcript(
    document_id: uuid.UUID,
    version_no: int,
    session: SessionDep,
    user: CurrentUserDep,
) -> TranscriptOut:
    await ingestion_service.get_visible_document(session, user, document_id)
    version = await _resolve_version(session, document_id, version_no)
    rows = await session.scalars(
        select(Chunk)
        .where(Chunk.version_id == version.id, Chunk.kind == ChunkKind.AV)
        .order_by(Chunk.t0, Chunk.position)
    )
    return TranscriptOut(
        segments=[
            TranscriptSegmentApiOut(t0=c.t0, t1=c.t1, text=c.text, chunk_id=c.id)
            for c in rows
        ]
    )
