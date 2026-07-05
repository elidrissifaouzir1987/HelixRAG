"""Jeu de démo (006, T005 backend) — POST /demo/seed (admin).

Génère le corpus « Démo Omniscia » CÔTÉ SERVEUR (en mémoire, aucune clé API) et
l'injecte via le MÊME chemin que l'upload manuel : blob + IngestJob + file
(`ingest_document`). La collection « Démo Omniscia » est créée si absente.

Idempotent (FR-004, edge case « re-seed deux fois ») : la dédup exacte se fait par
hash sha256 du contenu, comme le pipeline (FR-008). Un fichier dont le contenu est
déjà un Document actif du corpus n'est PAS ré-enfilé → re-seed sans doublon (202 avec
une liste de jobs vide si tout est déjà présent).
"""

from __future__ import annotations

import hashlib

from fastapi import APIRouter, Request, status
from sqlalchemy import select

from helixrag_api.deps import AdminDep, SessionDep
from helixrag_api.schemas import DemoSeedOut, IngestJobOut
from helixrag_core.connectors.upload import get_or_create_upload_source
from helixrag_core.demo import COLLECTION_NAME, generate_demo_files
from helixrag_core.models.collection import Collection
from helixrag_core.models.document import Document, DocumentStatus
from helixrag_core.models.source import IngestJob, JobStatus

router = APIRouter(prefix="/demo", tags=["demo"])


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


async def _get_or_create_demo_collection(session: SessionDep) -> Collection:
    collection = await session.scalar(
        select(Collection).where(Collection.name == COLLECTION_NAME)
    )
    if collection is None:
        collection = Collection(
            name=COLLECTION_NAME,
            description="Corpus de démonstration multi-formats (généré, sans clé API).",
        )
        session.add(collection)
        await session.flush()
    return collection


@router.post("/seed", status_code=status.HTTP_202_ACCEPTED)
async def seed_demo(
    request: Request, session: SessionDep, admin: AdminDep
) -> DemoSeedOut:
    blob_store = request.app.state.blob_store
    job_queue = request.app.state.job_queue

    collection = await _get_or_create_demo_collection(session)
    source = await get_or_create_upload_source(session, collection.id)

    files = generate_demo_files()

    # Hashes déjà présents (documents actifs) → dédup idempotente : on n'enfile pas
    # un contenu déjà ingéré (même clé que le pipeline : sha256 des octets bruts).
    existing_hashes = set(
        await session.scalars(
            select(Document.content_hash).where(
                Document.status == DocumentStatus.ACTIVE
            )
        )
    )

    # Fenêtre re-seed : un 2e appel AVANT la fin de l'ingestion ne voit pas encore
    # les Documents — on saute aussi les fichiers dont un job est en file/en cours.
    in_flight_names = set(
        await session.scalars(
            select(IngestJob.filename).where(
                IngestJob.collection_id == collection.id,
                IngestJob.status.in_([JobStatus.PENDING, JobStatus.RUNNING]),
            )
        )
    )

    created: list[IngestJob] = []
    for demo in files:
        content_hash = hashlib.sha256(demo.data).hexdigest()
        if content_hash in existing_hashes or demo.filename in in_flight_names:
            continue  # déjà ingéré ou déjà en file → pas de doublon (idempotence)
        blob_key = await blob_store.put(demo.data)
        job = IngestJob(
            source_id=source.id,
            collection_id=collection.id,
            filename=demo.filename,
            blob_key=blob_key,
        )
        session.add(job)
        created.append(job)

    await session.flush()
    # Commit AVANT d'enfiler : le worker (LocalJobQueue, même process) doit voir le job.
    await session.commit()

    for job in created:
        await job_queue.enqueue("ingest_document", job_id=job.id)

    return DemoSeedOut(jobs=[_job_out(job) for job in created])
