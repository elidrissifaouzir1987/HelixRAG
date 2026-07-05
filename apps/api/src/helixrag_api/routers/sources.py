"""Sources & connecteurs — lecture (US1) + gestion complète des sources vivantes (US3).

GET /connectors et GET /sources restent en lecture, filtrés par collections.
Les écritures (POST/PATCH/DELETE/sync/authorize) sont réservées aux admins
(constitution VI). La synchronisation est déléguée à la file de jobs via le handler
`sync_source` enregistré dans main.py.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Request, Response, status

from helixrag_api.deps import AdminDep, CurrentUserDep, SessionDep, SettingsDep
from helixrag_api.schemas import (
    GDriveAuthorizeIn,
    SourceCreateIn,
    SourceOut,
    SourcePatchIn,
    SourceRunOut,
    SyncOut,
)
from helixrag_core.connectors.base import list_connectors
from helixrag_core.errors import ForbiddenError, NotFoundError
from helixrag_core.models import Source, SourceRun, UserRole
from helixrag_core.models.source import SourceStatus
from helixrag_core.services import ingestion_service, source_service

router = APIRouter(tags=["sources"])

# Champs de config à ne jamais renvoyer (secrets saisis par formulaire).
_SECRET_KEYS = {"client_secret", "password", "token", "secret"}


def _scrub_config(config: dict[str, Any]) -> dict[str, Any]:
    return {
        k: ("••••" if k in _SECRET_KEYS and v else v)
        for k, v in config.items()
        if not k.startswith("_")
    }


def _run_out(run: SourceRun | None) -> SourceRunOut | None:
    if run is None:
        return None
    return SourceRunOut(
        id=run.id,
        started_at=run.started_at,
        finished_at=run.finished_at,
        status=run.status.value,
        stats=run.stats,
        error=run.error,
    )


def _source_out(
    source: Source,
    collection_id: uuid.UUID,
    collection_name: str,
    last_run: SourceRun | None,
) -> SourceOut:
    config = _scrub_config(source.config)
    # Google Drive non autorisé : exposer l'URL d'autorisation (contrat api.md §Drive).
    if source.connector_slug == "gdrive" and source.credentials is None:
        try:
            from helixrag_core.connectors.gdrive import authorize_url

            config["authorize_url"] = authorize_url(source.config)
        except Exception:  # config incomplète : pas d'URL, pas d'erreur bloquante
            pass
    return SourceOut(
        id=source.id,
        connector_slug=source.connector_slug,
        name=source.name,
        collection={"id": collection_id, "name": collection_name},
        config=config,
        schedule=source.schedule,
        status=source.status.value,
        cursor_summary=source_service.cursor_summary(source),
        last_run=_run_out(last_run),
        created_at=source.created_at,
    )


async def _load_visible_source(
    session: SessionDep, user: CurrentUserDep, source_id: uuid.UUID
) -> tuple[Source, uuid.UUID, str]:
    """Source + collection, filtrée par visibilité (non visible → 404)."""
    from sqlalchemy import select

    from helixrag_core.models import Collection

    query = (
        select(Source, Collection.id, Collection.name)
        .join(Collection, Collection.id == Source.collection_id)
        .where(Source.id == source_id)
    )
    if user.role != UserRole.ADMIN:
        from helixrag_core.models import CollectionMember

        visible = select(CollectionMember.collection_id).where(
            CollectionMember.user_id == user.id
        )
        query = query.where(Source.collection_id.in_(visible))
    row = (await session.execute(query)).first()
    if row is None:
        raise NotFoundError()
    return row[0], row[1], row[2]


@router.get("/connectors")
async def get_connectors(user: CurrentUserDep) -> list[dict[str, Any]]:
    return [
        {
            "slug": connector.slug,
            "title": connector.title,
            "description": connector.description,
            "config_schema": connector.config_schema,
        }
        for connector in list_connectors()
    ]


@router.get("/sources")
async def get_sources(session: SessionDep, user: CurrentUserDep) -> list[SourceOut]:
    infos = await ingestion_service.list_sources_visible(session, user)
    return [
        _source_out(info.source, info.collection.id, info.collection.name, info.last_run)
        for info in infos
    ]


@router.post("/sources", status_code=status.HTTP_201_CREATED)
async def create_source(
    body: SourceCreateIn, session: SessionDep, settings: SettingsDep, admin: AdminDep
) -> SourceOut:
    from helixrag_core.services import collection_service

    collection = await collection_service.get_visible_collection(
        session, admin, body.collection_id
    )
    source = await source_service.create_source(
        session,
        connector_slug=body.connector_slug,
        name=body.name,
        collection_id=body.collection_id,
        config=dict(body.config),
        schedule=body.schedule,
        settings=settings,
    )
    await session.flush()
    return _source_out(source, collection.id, collection.name, None)


@router.patch("/sources/{source_id}")
async def patch_source(
    source_id: uuid.UUID,
    body: SourcePatchIn,
    session: SessionDep,
    settings: SettingsDep,
    admin: AdminDep,
) -> SourceOut:
    source, coll_id, coll_name = await _load_visible_source(session, admin, source_id)
    new_status: SourceStatus | None = None
    if body.status is not None:
        try:
            new_status = SourceStatus(body.status)
        except ValueError as exc:
            from helixrag_core.errors import AppError

            raise AppError(f"Statut invalide : {body.status}") from exc
        if new_status == SourceStatus.ERROR:
            raise ForbiddenError("Le statut « error » est géré par le système.")
    fields = body.model_fields_set
    await source_service.update_source(
        session,
        source_id,
        name=body.name,
        config=dict(body.config) if body.config is not None else None,
        schedule=body.schedule,
        schedule_set="schedule" in fields,
        status=new_status,
        settings=settings,
    )
    last_run = await _latest_run(session, source_id)
    return _source_out(source, coll_id, coll_name, last_run)


@router.delete("/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(
    source_id: uuid.UUID, session: SessionDep, admin: AdminDep
) -> Response:
    await _load_visible_source(session, admin, source_id)
    await source_service.delete_source(session, source_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/sources/{source_id}/sync", status_code=status.HTTP_202_ACCEPTED)
async def sync_source(
    source_id: uuid.UUID, request: Request, session: SessionDep, admin: AdminDep
) -> SyncOut:
    await _load_visible_source(session, admin, source_id)
    run = await source_service.start_run(session, source_id)
    run_id = run.id
    # Commit AVANT d'enfiler : le worker doit voir le run `running`.
    await session.commit()
    await request.app.state.job_queue.enqueue("sync_source", run_id=run_id)
    return SyncOut(run_id=run_id)


@router.get("/sources/{source_id}/runs")
async def get_source_runs(
    source_id: uuid.UUID,
    session: SessionDep,
    user: CurrentUserDep,
    limit: int = 20,
) -> list[SourceRunOut]:
    # Visible par les membres de la collection de la source.
    await _load_visible_source(session, user, source_id)
    from sqlalchemy import select

    rows = await session.scalars(
        select(SourceRun)
        .where(SourceRun.source_id == source_id)
        .order_by(SourceRun.started_at.desc())
        .limit(min(limit, 100))
    )
    result = [_run_out(run) for run in rows]
    return [r for r in result if r is not None]


@router.post("/sources/{source_id}/gdrive/authorize")
async def gdrive_authorize(
    source_id: uuid.UUID,
    body: GDriveAuthorizeIn,
    session: SessionDep,
    settings: SettingsDep,
    admin: AdminDep,
) -> SourceOut:
    source, coll_id, coll_name = await _load_visible_source(session, admin, source_id)
    await source_service.store_gdrive_tokens(session, settings, source_id, body.code)
    last_run = await _latest_run(session, source_id)
    return _source_out(source, coll_id, coll_name, last_run)


async def _latest_run(session: SessionDep, source_id: uuid.UUID) -> SourceRun | None:
    from sqlalchemy import select

    run: SourceRun | None = await session.scalar(
        select(SourceRun)
        .where(SourceRun.source_id == source_id)
        .order_by(SourceRun.started_at.desc())
        .limit(1)
    )
    return run
