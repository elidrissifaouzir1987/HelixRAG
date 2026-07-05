"""Protocole Connector + registre (constitution V, T016).

Un connecteur est découvert via les entry points `helixrag.connectors` (un package
tiers en ajoute sans toucher au cœur). Un repli statique interne garantit que les
connecteurs livrés sont toujours présents, même hors installation par entry point
(tests, exécution depuis les sources).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from importlib.metadata import entry_points
from typing import Any, ClassVar, Protocol, runtime_checkable

from helixrag_core.errors import NotFoundError

ENTRY_POINT_GROUP = "helixrag.connectors"


@dataclass(frozen=True)
class DiscoveredItem:
    """Un élément trouvé par un connecteur, prêt à devenir un job d'ingestion."""

    path: str
    data: bytes
    meta: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class Connector(Protocol):
    slug: ClassVar[str]
    title: ClassVar[str]
    description: ClassVar[str]
    config_schema: ClassVar[dict[str, Any]]

    def discover(self, config: dict[str, Any]) -> AsyncIterator[DiscoveredItem]: ...

    async def fetch(self, config: dict[str, Any], path: str) -> bytes: ...

    async def changes(
        self, config: dict[str, Any], cursor: dict[str, Any] | None
    ) -> tuple[list[DiscoveredItem], dict[str, Any]]: ...

    def map_permissions(self, config: dict[str, Any]) -> dict[str, Any]: ...


def _static_registry() -> dict[str, Connector]:
    # Repli interne : les connecteurs livrés, toujours disponibles.
    from helixrag_core.connectors.confluence import ConfluenceConnector
    from helixrag_core.connectors.crawler import CrawlerConnector
    from helixrag_core.connectors.folder import FolderConnector
    from helixrag_core.connectors.gdrive import GDriveConnector
    from helixrag_core.connectors.git import GitConnector
    from helixrag_core.connectors.rss import RSSConnector
    from helixrag_core.connectors.sharepoint import SharePointConnector
    from helixrag_core.connectors.upload import UploadConnector

    connectors: list[Connector] = [
        UploadConnector(),
        FolderConnector(),
        GitConnector(),
        GDriveConnector(),
        CrawlerConnector(),
        RSSConnector(),
        SharePointConnector(),
        ConfluenceConnector(),
    ]
    return {c.slug: c for c in connectors}


def _load_registry() -> dict[str, Connector]:
    registry = _static_registry()
    try:
        eps = entry_points(group=ENTRY_POINT_GROUP)
    except Exception:
        return registry
    for ep in eps:
        try:
            connector_cls = ep.load()
            connector = connector_cls()
        except Exception:
            continue
        registry[connector.slug] = connector
    return registry


def list_connectors() -> list[Connector]:
    return sorted(_load_registry().values(), key=lambda c: c.slug)


def get_connector(slug: str) -> Connector:
    connector = _load_registry().get(slug)
    if connector is None:
        raise NotFoundError(f"Connecteur inconnu : {slug}")
    return connector
