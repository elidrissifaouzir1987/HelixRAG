"""Requêtes d'ingestion filtrées par collections (constitution VI, SC-007).

Documents, versions, chunks et jobs ne sont JAMAIS lus sans jointure
`document_locations → sources → collections` (ou `ingest_jobs.collection_id`)
intersectée avec les collections de l'utilisateur — l'admin voit tout. Le filtrage
vit DANS la requête, jamais en post-traitement.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.errors import NotFoundError
from helixrag_core.models import (
    Collection,
    CollectionMember,
    Document,
    DocumentLocation,
    DocumentVersion,
    IngestJob,
    Source,
    SourceRun,
    User,
    UserRole,
)
from helixrag_core.models.document import Chunk, DocType, DocumentStatus
from helixrag_core.models.source import JobStatus


def _visible_collection_ids(user: User) -> Select[tuple[uuid.UUID]]:
    query = select(CollectionMember.collection_id)
    return query.where(CollectionMember.user_id == user.id)


@dataclass(frozen=True)
class DocumentRow:
    document: Document
    collection_id: uuid.UUID
    collection_name: str
    locations_count: int
    current_version_no: int | None


def _document_collection_join(query: Select[Any]) -> Select[Any]:
    return (
        query.join(DocumentLocation, DocumentLocation.document_id == Document.id)
        .join(Source, Source.id == DocumentLocation.source_id)
        .join(Collection, Collection.id == Source.collection_id)
    )


async def list_documents(
    session: AsyncSession,
    user: User,
    *,
    doc_type: DocType | None = None,
    source_id: uuid.UUID | None = None,
    collection_id: uuid.UUID | None = None,
    status: DocumentStatus | None = None,
    q: str | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[DocumentRow], int]:
    current_no = (
        select(func.max(DocumentVersion.version_no))
        .where(
            DocumentVersion.document_id == Document.id,
            DocumentVersion.is_current.is_(True),
        )
        .correlate(Document)
        .scalar_subquery()
    )
    loc_count = (
        select(func.count(DocumentLocation.id))
        .where(DocumentLocation.document_id == Document.id)
        .correlate(Document)
        .scalar_subquery()
    )

    base = _document_collection_join(
        select(
            Document,
            Collection.id.label("collection_id"),
            Collection.name.label("collection_name"),
            loc_count.label("locations_count"),
            current_no.label("current_version_no"),
        )
    )
    base = _apply_visibility(base, user)
    base = _apply_document_filters(
        base, doc_type=doc_type, source_id=source_id, collection_id=collection_id,
        status=status, q=q, created_from=created_from, created_to=created_to,
    )
    base = base.group_by(Document.id, Collection.id, Collection.name)

    total = await _count_distinct_documents(
        session, user, doc_type=doc_type, source_id=source_id,
        collection_id=collection_id, status=status, q=q,
        created_from=created_from, created_to=created_to,
    )

    rows = await session.execute(
        base.order_by(Document.created_at.desc(), Document.id).limit(limit).offset(offset)
    )
    result: list[DocumentRow] = []
    for doc, coll_id, coll_name, locs, cur_no in rows.all():
        result.append(
            DocumentRow(
                document=doc,
                collection_id=coll_id,
                collection_name=coll_name,
                locations_count=int(locs),
                current_version_no=int(cur_no) if cur_no is not None else None,
            )
        )
    return result, total


def _apply_visibility(query: Select[Any], user: User) -> Select[Any]:
    if user.role != UserRole.ADMIN:
        query = query.where(Source.collection_id.in_(_visible_collection_ids(user)))
    return query


def _apply_document_filters(
    query: Select[Any],
    *,
    doc_type: DocType | None,
    source_id: uuid.UUID | None,
    collection_id: uuid.UUID | None,
    status: DocumentStatus | None,
    q: str | None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
) -> Select[Any]:
    if doc_type is not None:
        query = query.where(Document.doc_type == doc_type)
    if source_id is not None:
        query = query.where(DocumentLocation.source_id == source_id)
    if collection_id is not None:
        query = query.where(Source.collection_id == collection_id)
    if status is not None:
        query = query.where(Document.status == status)
    if q:
        query = query.where(Document.title.ilike(f"%{q}%"))
    if created_from is not None:
        query = query.where(Document.created_at >= created_from)
    if created_to is not None:
        query = query.where(Document.created_at <= created_to)
    return query


async def _count_distinct_documents(
    session: AsyncSession,
    user: User,
    *,
    doc_type: DocType | None,
    source_id: uuid.UUID | None,
    collection_id: uuid.UUID | None,
    status: DocumentStatus | None,
    q: str | None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
) -> int:
    count_query = _document_collection_join(select(Document.id))
    count_query = _apply_visibility(count_query, user)
    count_query = _apply_document_filters(
        count_query, doc_type=doc_type, source_id=source_id,
        collection_id=collection_id, status=status, q=q,
        created_from=created_from, created_to=created_to,
    )
    subq = count_query.distinct().subquery()
    total = await session.scalar(select(func.count()).select_from(subq))
    return int(total or 0)


async def get_visible_document(
    session: AsyncSession, user: User, document_id: uuid.UUID
) -> Document:
    query = _document_collection_join(select(Document)).where(Document.id == document_id)
    query = _apply_visibility(query, user)
    document: Document | None = await session.scalar(query.limit(1))
    if document is None:
        raise NotFoundError()
    return document


@dataclass(frozen=True)
class LocationRow:
    source_name: str
    connector_slug: str
    path: str
    last_seen_at: datetime


async def list_locations(
    session: AsyncSession, document_id: uuid.UUID
) -> list[LocationRow]:
    rows = await session.execute(
        select(
            Source.name, Source.connector_slug, DocumentLocation.path,
            DocumentLocation.last_seen_at,
        )
        .join(Source, Source.id == DocumentLocation.source_id)
        .where(DocumentLocation.document_id == document_id)
        .order_by(DocumentLocation.first_seen_at)
    )
    return [
        LocationRow(source_name=n, connector_slug=s, path=p, last_seen_at=ls)
        for n, s, p, ls in rows.all()
    ]


async def list_versions(
    session: AsyncSession, document_id: uuid.UUID
) -> list[DocumentVersion]:
    rows = await session.scalars(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version_no.desc())
    )
    return list(rows)


async def collection_of_document(
    session: AsyncSession, document_id: uuid.UUID
) -> tuple[uuid.UUID, str]:
    row = await session.execute(
        select(Collection.id, Collection.name)
        .join(Source, Source.collection_id == Collection.id)
        .join(DocumentLocation, DocumentLocation.source_id == Source.id)
        .where(DocumentLocation.document_id == document_id)
        .order_by(DocumentLocation.first_seen_at)
        .limit(1)
    )
    result = row.first()
    if result is None:
        raise NotFoundError()
    return result[0], result[1]


async def list_chunks(
    session: AsyncSession,
    document_id: uuid.UUID,
    *,
    version_no: int | None = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[Chunk], int]:
    version = await _resolve_version(session, document_id, version_no)
    if version is None:
        return [], 0
    base = select(Chunk).where(
        Chunk.version_id == version.id, Chunk.duplicate_of.is_(None)
    )
    total = await session.scalar(
        select(func.count())
        .select_from(Chunk)
        .where(Chunk.version_id == version.id, Chunk.duplicate_of.is_(None))
    )
    rows = await session.scalars(
        base.order_by(Chunk.position).limit(limit).offset(offset)
    )
    return list(rows), int(total or 0)


async def _resolve_version(
    session: AsyncSession, document_id: uuid.UUID, version_no: int | None
) -> DocumentVersion | None:
    query = select(DocumentVersion).where(DocumentVersion.document_id == document_id)
    if version_no is not None:
        query = query.where(DocumentVersion.version_no == version_no)
    else:
        query = query.where(DocumentVersion.is_current.is_(True))
    version: DocumentVersion | None = await session.scalar(query.limit(1))
    return version


# ── File d'ingestion ─────────────────────────────────────────────────────────


async def list_ingest_jobs(
    session: AsyncSession,
    user: User,
    *,
    status: JobStatus | None = None,
    collection_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[IngestJob]:
    query = select(IngestJob)
    if user.role != UserRole.ADMIN:
        query = query.where(IngestJob.collection_id.in_(_visible_collection_ids(user)))
    if status is not None:
        query = query.where(IngestJob.status == status)
    if collection_id is not None:
        query = query.where(IngestJob.collection_id == collection_id)
    rows = await session.scalars(
        query.order_by(IngestJob.created_at.desc(), IngestJob.id)
        .limit(limit)
        .offset(offset)
    )
    return list(rows)


async def get_visible_job(
    session: AsyncSession, user: User, job_id: uuid.UUID
) -> IngestJob:
    query = select(IngestJob).where(IngestJob.id == job_id)
    if user.role != UserRole.ADMIN:
        query = query.where(IngestJob.collection_id.in_(_visible_collection_ids(user)))
    job = await session.scalar(query)
    if job is None:
        raise NotFoundError()
    return job


@dataclass(frozen=True)
class SourceInfo:
    source: Source
    collection: Collection
    last_run: SourceRun | None


async def list_sources_visible(session: AsyncSession, user: User) -> list[SourceInfo]:
    query = (
        select(Source, Collection)
        .join(Collection, Collection.id == Source.collection_id)
        .order_by(Source.created_at)
    )
    if user.role != UserRole.ADMIN:
        query = query.where(Source.collection_id.in_(_visible_collection_ids(user)))
    rows = (await session.execute(query)).all()
    infos: list[SourceInfo] = []
    for source, collection in rows:
        last_run = await session.scalar(
            select(SourceRun)
            .where(SourceRun.source_id == source.id)
            .order_by(SourceRun.started_at.desc())
            .limit(1)
        )
        infos.append(SourceInfo(source=source, collection=collection, last_run=last_run))
    return infos
