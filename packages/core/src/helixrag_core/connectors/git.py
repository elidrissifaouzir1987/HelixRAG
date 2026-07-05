"""Connecteur Git (T027, US3, SC-006).

Clone superficiel d'un dépôt (chemin local ou URL) dans un cache
`data/git/<source_id>` ; delta natif par diff `sha..HEAD` (A/M/D) → seuls les
fichiers réellement touchés par un commit sont retraités (SC-006 : 2 fichiers sur
200 → 2 jobs). Le curseur porte le SHA du dernier HEAD synchronisé.

Le SHA du dépôt n'étant connu qu'à l'exécution, le cache est adressé par
`source_id`, transmis dans la config au moment du run (`config["_source_id"]`,
injecté par le service de synchronisation).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, ClassVar

from git import Repo

from helixrag_core.connectors.base import DiscoveredItem
from helixrag_core.errors import AppError
from helixrag_core.ingestion.extractors.base import is_supported

GIT_SLUG = "git"


class GitConfigError(AppError):
    code = "source_config_invalid"
    status = 422
    default_message = "Configuration Git invalide"


def _url(config: dict[str, Any]) -> str:
    raw = config.get("url")
    if not raw or not isinstance(raw, str):
        raise GitConfigError("Le champ « url » est requis.")
    return raw


def _branch(config: dict[str, Any]) -> str | None:
    branch = config.get("branch")
    return branch if isinstance(branch, str) and branch else None


def _cache_dir(config: dict[str, Any]) -> Path:
    root = Path(config.get("_git_cache_root", "./data/git"))
    source_id = config.get("_source_id")
    if not source_id:
        raise GitConfigError("source_id manquant pour le cache Git.")
    return root / str(source_id)


def _ensure_repo(config: dict[str, Any]) -> Repo:
    """Clone (superficiel) si absent, sinon fetch le distant. Retourne le Repo."""
    dest = _cache_dir(config)
    url = _url(config)
    branch = _branch(config)
    if (dest / ".git").exists():
        repo = Repo(dest)
        try:
            repo.remotes.origin.fetch()
        except Exception as exc:  # dépôt local sans remote, etc.
            raise AppError(f"Échec du fetch Git : {exc}") from exc
        if branch:
            repo.git.checkout(branch)
            repo.git.reset("--hard", f"origin/{branch}")
        else:
            repo.git.reset("--hard", _default_remote_head(repo))
        return repo
    dest.mkdir(parents=True, exist_ok=True)
    kwargs: dict[str, Any] = {"depth": 1}
    if branch:
        kwargs["branch"] = branch
    try:
        return Repo.clone_from(url, dest, **kwargs)
    except Exception as exc:
        raise AppError(f"Échec du clone Git : {exc}") from exc


def _default_remote_head(repo: Repo) -> str:
    try:
        return f"origin/{repo.active_branch.name}"
    except Exception:
        return "origin/HEAD"


def _head_sha(repo: Repo) -> str:
    return repo.head.commit.hexsha


def _tracked_paths(repo: Repo) -> list[str]:
    """Chemins des fichiers du HEAD dont l'extension est supportée."""
    tree = repo.head.commit.tree
    paths: list[str] = []
    for obj in tree.traverse():
        blob: Any = obj
        if getattr(blob, "type", None) != "blob":
            continue
        path = str(blob.path)
        if is_supported(path):
            paths.append(path)
    return sorted(paths)


def _read_blob(repo: Repo, path: str) -> bytes:
    data: bytes = repo.head.commit.tree[path].data_stream.read()
    return data


class GitConnector:
    slug: ClassVar[str] = GIT_SLUG
    title: ClassVar[str] = "Dépôt Git"
    description: ClassVar[str] = (
        "Synchroniser les documents d'un dépôt Git (delta par commit)."
    )
    config_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "required": ["url"],
        "properties": {
            "url": {"type": "string", "title": "URL ou chemin du dépôt"},
            "branch": {"type": "string", "title": "Branche (optionnel)"},
        },
    }

    async def discover(self, config: dict[str, Any]) -> AsyncIterator[DiscoveredItem]:
        repo = _ensure_repo(config)
        for path in _tracked_paths(repo):
            yield DiscoveredItem(path=path, data=_read_blob(repo, path), meta={})

    async def fetch(self, config: dict[str, Any], path: str) -> bytes:
        repo = _ensure_repo(config)
        return _read_blob(repo, path)

    async def changes(
        self, config: dict[str, Any], cursor: dict[str, Any] | None
    ) -> tuple[list[DiscoveredItem], dict[str, Any]]:
        """Diff `cursor.sha .. HEAD` : seuls les fichiers touchés (SC-006)."""
        repo = _ensure_repo(config)
        head = _head_sha(repo)
        previous_sha = (cursor or {}).get("sha")
        if not previous_sha:
            # Première synchro : découverte complète.
            items = [
                DiscoveredItem(path=p, data=_read_blob(repo, p), meta={})
                for p in _tracked_paths(repo)
            ]
            return items, {"sha": head}
        if previous_sha == head:
            return [], {"sha": head}

        items = []
        diff = repo.commit(previous_sha).diff(repo.head.commit)
        for change in diff:
            path = change.b_path or change.a_path
            if path is None or not is_supported(path):
                continue
            if change.deleted_file:
                items.append(DiscoveredItem(path=path, data=b"", meta={"deleted": True}))
            else:
                items.append(
                    DiscoveredItem(path=path, data=_read_blob(repo, path), meta={})
                )
        return items, {"sha": head}

    def map_permissions(self, config: dict[str, Any]) -> dict[str, Any]:
        return {}

    @staticmethod
    def cursor_summary(cursor: dict[str, Any] | None) -> str | None:
        sha = (cursor or {}).get("sha")
        return sha[:8] if isinstance(sha, str) else None
