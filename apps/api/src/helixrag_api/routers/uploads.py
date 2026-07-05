"""POST /uploads — dépôt manuel multipart (T016, contrat api.md).

Membre de la collection requis (viewer global → 403 ; collection non visible → 404).
Garde-fous : taille ≤ settings.max_upload_mb (413), extension supportée (415).
Un IngestJob par fichier ; chacun est enfilé (`ingest_document`) → 202.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, File, Form, Request, UploadFile, status

from helixrag_api.deps import CurrentUserDep, SessionDep, SettingsDep
from helixrag_api.schemas import IngestJobOut, UploadResponse
from helixrag_core.connectors.upload import get_or_create_upload_source
from helixrag_core.errors import FileTooLargeError, ForbiddenError
from helixrag_core.ingestion.extractors.base import is_supported
from helixrag_core.models import User, UserRole
from helixrag_core.models.source import IngestJob
from helixrag_core.services import collection_service

router = APIRouter(prefix="/uploads", tags=["uploads"])


async def _require_upload_access(
    session: SessionDep, user: User, collection_id: uuid.UUID
) -> None:
    # Collection non visible → 404 (ne révèle pas son existence, comme 001).
    await collection_service.get_visible_collection(session, user, collection_id)
    # Viewer global : lecture seule, jamais de dépôt.
    if user.role == UserRole.VIEWER:
        raise ForbiddenError()


def _job_out(job: IngestJob) -> IngestJobOut:
    return IngestJobOut(
        id=job.id,
        filename=job.filename,
        status=job.status,
        stage=job.stage,
        progress=job.progress,
        error=job.error,
        document_id=job.document_id,
        source_id=job.source_id,
        collection_id=job.collection_id,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def upload_files(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    user: CurrentUserDep,
    collection_id: uuid.UUID = Form(...),  # noqa: B008 - dépendance FastAPI standard
    files: list[UploadFile] = File(...),  # noqa: B008 - dépendance FastAPI standard
) -> UploadResponse:
    await _require_upload_access(session, user, collection_id)

    blob_store = request.app.state.blob_store
    job_queue = request.app.state.job_queue
    max_bytes = settings.max_upload_mb * 1024 * 1024

    source = await get_or_create_upload_source(session, collection_id)

    created: list[IngestJob] = []
    for upload in files:
        filename = upload.filename or "sans-nom"
        if not is_supported(filename):
            from helixrag_core.errors import UnsupportedFormatError

            raise UnsupportedFormatError(f"Format non supporté : {filename}")
        data = await upload.read()
        if len(data) > max_bytes:
            raise FileTooLargeError(
                f"{filename} dépasse la limite de {settings.max_upload_mb} Mo"
            )
        blob_key = await blob_store.put(data)
        job = IngestJob(
            source_id=source.id,
            collection_id=collection_id,
            filename=filename,
            blob_key=blob_key,
        )
        session.add(job)
        created.append(job)

    await session.flush()
    # Commit AVANT d'enfiler : le worker (même process en Local) doit voir le job.
    await session.commit()

    for job in created:
        await job_queue.enqueue("ingest_document", job_id=job.id)

    return UploadResponse(jobs=[_job_out(job) for job in created])
