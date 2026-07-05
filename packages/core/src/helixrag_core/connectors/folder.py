"""Connecteur « Dossier surveillé » (T026, US3).

Scan récursif d'un dossier local (extensions supportées seulement) ; delta par
empreinte {path: (mtime, size)} stockée dans le curseur — ajouts / modifications /
suppressions détectés sans relire tout le contenu. Un chemin inexistant lève une
erreur propre, remontée au run par le service de synchronisation.
"""

from __future__ import annotations

import fnmatch
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, ClassVar

from helixrag_core.connectors.base import DiscoveredItem
from helixrag_core.errors import AppError
from helixrag_core.ingestion.extractors.base import is_supported

FOLDER_SLUG = "folder"


class FolderConfigError(AppError):
    code = "source_config_invalid"
    status = 422
    default_message = "Configuration du dossier invalide"


def _root(config: dict[str, Any]) -> Path:
    raw = config.get("path")
    if not raw or not isinstance(raw, str):
        raise FolderConfigError("Le champ « path » est requis.")
    return Path(raw)


def _matches_any(path: str, globs: list[str] | None) -> bool:
    if not globs:
        return False
    return any(fnmatch.fnmatch(path, pattern) for pattern in globs)


def _iter_files(config: dict[str, Any]) -> list[tuple[str, Path]]:
    """(rel_path, absolute_path) des fichiers supportés, filtrés par globs."""
    root = _root(config)
    if not root.exists():
        raise AppError(f"Dossier introuvable : {root}")
    if not root.is_dir():
        raise AppError(f"Le chemin n'est pas un dossier : {root}")
    include = config.get("include_globs") or None
    exclude = config.get("exclude_globs") or None
    found: list[tuple[str, Path]] = []
    for entry in sorted(root.rglob("*")):
        if not entry.is_file():
            continue
        rel = entry.relative_to(root).as_posix()
        if not is_supported(entry.name):
            continue
        # include vide → tout est inclus ; sinon il faut matcher un motif.
        if include and not _matches_any(rel, include):
            continue
        if _matches_any(rel, exclude):
            continue
        found.append((rel, entry))
    return found


def _fingerprint(path: Path) -> list[float]:
    stat = path.stat()
    return [stat.st_mtime, float(stat.st_size)]


class FolderConnector:
    slug: ClassVar[str] = FOLDER_SLUG
    title: ClassVar[str] = "Dossier surveillé"
    description: ClassVar[str] = (
        "Synchroniser récursivement les fichiers d'un dossier local."
    )
    config_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "required": ["path"],
        "properties": {
            "path": {"type": "string", "title": "Chemin du dossier"},
            "include_globs": {
                "type": "array",
                "items": {"type": "string"},
                "title": "Motifs inclus (glob)",
            },
            "exclude_globs": {
                "type": "array",
                "items": {"type": "string"},
                "title": "Motifs exclus (glob)",
            },
        },
    }

    async def discover(self, config: dict[str, Any]) -> AsyncIterator[DiscoveredItem]:
        for rel, entry in _iter_files(config):
            yield DiscoveredItem(path=rel, data=entry.read_bytes(), meta={})

    async def fetch(self, config: dict[str, Any], path: str) -> bytes:
        return (_root(config) / path).read_bytes()

    async def changes(
        self, config: dict[str, Any], cursor: dict[str, Any] | None
    ) -> tuple[list[DiscoveredItem], dict[str, Any]]:
        """Delta par empreinte (mtime, size). Ajouts/modifs → items ; suppressions
        signalées via meta['deleted']=True (data vide).
        """
        previous: dict[str, Any] = (cursor or {}).get("files", {})
        current: dict[str, list[float]] = {}
        items: list[DiscoveredItem] = []
        for rel, entry in _iter_files(config):
            fp = _fingerprint(entry)
            current[rel] = fp
            if previous.get(rel) != fp:
                items.append(DiscoveredItem(path=rel, data=entry.read_bytes(), meta={}))
        for rel in previous:
            if rel not in current:
                items.append(DiscoveredItem(path=rel, data=b"", meta={"deleted": True}))
        return items, {"files": current}

    def map_permissions(self, config: dict[str, Any]) -> dict[str, Any]:
        return {}

    @staticmethod
    def cursor_summary(cursor: dict[str, Any] | None) -> str | None:
        if not cursor:
            return None
        count = len((cursor or {}).get("files", {}))
        return f"{count} fichier(s) suivi(s)"
