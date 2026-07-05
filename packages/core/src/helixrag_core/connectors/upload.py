"""Connecteur upload manuel (T016).

Le dépôt manuel n'a pas de source à découvrir : chaque collection possède une
source « Uploads » implicite, créée à la volée au premier dépôt. Les fichiers
arrivent par l'API (`POST /uploads`), pas par un `discover`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any, ClassVar

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.connectors.base import DiscoveredItem
from helixrag_core.models.source import Source

UPLOAD_SLUG = "upload"
UPLOAD_SOURCE_NAME = "Uploads"


class UploadConnector:
    slug: ClassVar[str] = UPLOAD_SLUG
    title: ClassVar[str] = "Dépôt manuel"
    description: ClassVar[str] = "Déposer des fichiers directement dans une collection."
    config_schema: ClassVar[dict[str, Any]] = {"type": "object", "properties": {}}

    async def discover(self, config: dict[str, Any]) -> AsyncIterator[DiscoveredItem]:
        # Rien à découvrir : l'upload est piloté par l'API.
        return
        yield  # pragma: no cover - fait de discover un générateur asynchrone

    async def fetch(self, config: dict[str, Any], path: str) -> bytes:
        raise NotImplementedError("upload : les octets arrivent par l'API")

    async def changes(
        self, config: dict[str, Any], cursor: dict[str, Any] | None
    ) -> tuple[list[DiscoveredItem], dict[str, Any]]:
        return [], cursor or {}

    def map_permissions(self, config: dict[str, Any]) -> dict[str, Any]:
        return {}


async def get_or_create_upload_source(
    session: AsyncSession, collection_id: Any
) -> Source:
    """Source « Uploads » d'une collection, créée à la volée si absente."""
    source = await session.scalar(
        select(Source).where(
            Source.collection_id == collection_id,
            Source.connector_slug == UPLOAD_SLUG,
            Source.name == UPLOAD_SOURCE_NAME,
        )
    )
    if source is None:
        source = Source(
            connector_slug=UPLOAD_SLUG,
            name=UPLOAD_SOURCE_NAME,
            collection_id=collection_id,
            config={},
        )
        session.add(source)
        await session.flush()
    return source
