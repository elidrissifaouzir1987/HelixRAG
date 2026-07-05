"""Sources & connecteurs — lecture seule en US1 (la gestion complète arrive en US3)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from helixrag_api.deps import CurrentUserDep, SessionDep
from helixrag_core.connectors.base import list_connectors
from helixrag_core.services import ingestion_service

router = APIRouter(tags=["sources"])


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
async def get_sources(session: SessionDep, user: CurrentUserDep) -> list[dict[str, Any]]:
    infos = await ingestion_service.list_sources_visible(session, user)
    result: list[dict[str, Any]] = []
    for info in infos:
        last_run: dict[str, Any] | None = None
        if info.last_run is not None:
            last_run = {
                "id": str(info.last_run.id),
                "started_at": info.last_run.started_at.isoformat(),
                "finished_at": (
                    info.last_run.finished_at.isoformat() if info.last_run.finished_at else None
                ),
                "status": info.last_run.status.value,
                "stats": info.last_run.stats,
                "error": info.last_run.error,
            }
        result.append(
            {
                "id": str(info.source.id),
                "connector_slug": info.source.connector_slug,
                "name": info.source.name,
                "collection": {"id": str(info.collection.id), "name": info.collection.name},
                "config": info.source.config,  # jamais de credentials ici (bytes séparés)
                "schedule": info.source.schedule,
                "status": info.source.status.value,
                "cursor_summary": None,
                "last_run": last_run,
                "created_at": info.source.created_at.isoformat(),
            }
        )
    return result
