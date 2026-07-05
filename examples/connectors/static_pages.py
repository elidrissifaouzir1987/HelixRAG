"""Connecteur d'exemple « Pages statiques » — squelette pédagogique copiable.

Ce connecteur ne dépend d'AUCUN service externe : il expose une petite liste de
pages markdown embarquées dans sa configuration. Il sert de patron minimal et
autonome pour écrire un vrai connecteur (voir docs/connecteurs.md). Chaque page
devient un document markdown ingéré par le pipeline standard d'Omniscia.

Il implémente le protocole complet attendu par le cœur :

    slug / title / description / config_schema
    discover(config)            → listing complet (AsyncIterator[DiscoveredItem])
    fetch(config, path)         → octets d'un élément par son chemin
    changes(config, cursor)     → delta incrémental + nouveau curseur
    map_permissions(config)     → indice de permission (v1 : {} = niveau collection)

Aucun secret ici (pages publiques). Pour un connecteur authentifié, voir la
section « Secrets write-only » de docs/connecteurs.md : le champ sensible porte
``"writeOnly": True`` dans ``config_schema`` et arrive chiffré (Fernet) dans
``config["credentials"]`` à l'exécution.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import AsyncIterator
from typing import Any, ClassVar

from helixrag_core.connectors.base import DiscoveredItem
from helixrag_core.errors import AppError

SLUG = "static-pages"


class StaticPagesConfigError(AppError):
    """Configuration invalide → 422 avec message lisible côté admin."""

    code = "source_config_invalid"
    status = 422
    default_message = "Configuration « Pages statiques » invalide"


def _pages(config: dict[str, Any]) -> list[dict[str, str]]:
    """Valide et renvoie la liste des pages déclarées dans la configuration."""
    raw = config.get("pages")
    if not isinstance(raw, list) or not raw:
        raise StaticPagesConfigError("Le champ « pages » (liste non vide) est requis.")
    pages: list[dict[str, str]] = []
    for entry in raw:
        if not isinstance(entry, dict):
            raise StaticPagesConfigError("Chaque page doit être un objet.")
        title = str(entry.get("title", "")).strip()
        body = str(entry.get("body", "")).strip()
        if not title:
            raise StaticPagesConfigError("Chaque page requiert un « title ».")
        pages.append({"title": title, "body": body})
    return pages


def _slug_for(title: str) -> str:
    """Chemin déterministe et stable d'une page (identité inter-sync)."""
    base = re.sub(r"[^a-zA-Z0-9._-]+", "-", title).strip("-").lower() or "page"
    digest = hashlib.sha1(title.encode("utf-8")).hexdigest()[:8]
    return f"{base[:80]}-{digest}.md"


def _markdown(page: dict[str, str]) -> bytes:
    parts = [f"# {page['title']}", ""]
    if page["body"]:
        parts.extend([page["body"], ""])
    return "\n".join(parts).encode("utf-8")


class StaticPagesConnector:
    """Connecteur statique complet. Instanciable sans argument (registre)."""

    slug: ClassVar[str] = SLUG
    title: ClassVar[str] = "Pages statiques"
    description: ClassVar[str] = "Ingérer une liste de pages markdown déclarées en configuration."
    config_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "required": ["pages"],
        "properties": {
            "pages": {
                "type": "array",
                "title": "Pages",
                "items": {
                    "type": "object",
                    "required": ["title"],
                    "properties": {
                        "title": {"type": "string", "title": "Titre"},
                        "body": {"type": "string", "title": "Contenu markdown"},
                    },
                },
            }
        },
    }

    def _item(self, page: dict[str, str]) -> DiscoveredItem:
        return DiscoveredItem(
            path=_slug_for(page["title"]),
            data=_markdown(page),
            meta={"location": page["title"]},
        )

    async def discover(self, config: dict[str, Any]) -> AsyncIterator[DiscoveredItem]:
        """Listing complet : une page = un DiscoveredItem."""
        for page in _pages(config):
            yield self._item(page)

    async def fetch(self, config: dict[str, Any], path: str) -> bytes:
        """Octets d'un élément par son chemin (résolus à la volée ici)."""
        for page in _pages(config):
            if _slug_for(page["title"]) == path:
                return _markdown(page)
        raise AppError(f"Page introuvable : {path}")

    async def changes(
        self, config: dict[str, Any], cursor: dict[str, Any] | None
    ) -> tuple[list[DiscoveredItem], dict[str, Any]]:
        """Delta par titre déjà vu. Les chemins ABSENTS d'un ``changes`` ultérieur
        sont considérés supprimés par le cœur → documents orphelins passés « removed ».
        """
        seen = set((cursor or {}).get("seen", []))
        items: list[DiscoveredItem] = []
        current: list[str] = []
        for page in _pages(config):
            item = self._item(page)
            current.append(item.path)
            if item.path not in seen:
                items.append(item)
        return items, {"seen": current}

    def map_permissions(self, config: dict[str, Any]) -> dict[str, Any]:
        """v1 : la visibilité est portée par la collection de la source → aucun indice."""
        return {}
