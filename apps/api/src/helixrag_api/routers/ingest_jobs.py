"""File d'ingestion — GET /ingest/jobs + POST /ingest/jobs/{id}/retry (T016).

Liste filtrée par collections du user (admin : tout) ; retry uniquement sur un job
`failed` (sinon 409), incrémente `attempts` et ré-enfile → 202.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Request, status

from helixrag_api.deps import CurrentUserDep, SessionDep
from helixrag_api.schemas import IngestJobOut
from helixrag_core.errors import JobNotRetryableError
from helixrag_core.models.source import IngestJob, JobStatus
from helixrag_core.services import ingestion_service

router = APIRouter(prefix="/ingest/jobs", tags=["ingest"])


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


@router.get("")
async def list_jobs(
    session: SessionDep,
    user: CurrentUserDep,
    status: JobStatus | None = None,
    collection_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[IngestJobOut]:
    jobs = await ingestion_service.list_ingest_jobs(
        session, user, status=status, collection_id=collection_id,
        limit=limit, offset=offset,
    )
    return [_job_out(job) for job in jobs]


@router.post("/{job_id}/retry", status_code=status.HTTP_202_ACCEPTED)
async def retry_job(
    job_id: uuid.UUID, request: Request, session: SessionDep, user: CurrentUserDep
) -> IngestJobOut:
    job = await ingestion_service.get_visible_job(session, user, job_id)
    if job.status != JobStatus.FAILED:
        raise JobNotRetryableError()
    job.status = JobStatus.PENDING
    job.stage = None
    job.progress = 0.0
    job.error = None
    job.attempts += 1
    await session.flush()
    await session.commit()

    await request.app.state.job_queue.enqueue("ingest_document", job_id=job.id)
    return _job_out(job)
