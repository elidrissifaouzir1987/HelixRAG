"""Connecteur Confluence Cloud (005, R4, US3).

Pages d'un espace via l'API REST v2 (auth *basic* email:api_token). Le
``api_token`` passe par le champ credentials chiffré des sources (Fernet) ; il
n'est jamais relu ni logué.

Le corps ``storage`` (XHTML Confluence) est converti en markdown structuré par un
parseur simple, SANS dépendance lourde : titres ``h1``-``h6`` → ``#``…``######``,
listes ``ul``/``ol``, paragraphes ; tout XHTML non converti est réduit à un texte
brut propre. Chaque page devient un document ``.md`` ; son URL Confluence est sa
localisation.

Delta (``changes``) : le curseur porte ``{page_versions: {id: version}}`` ; une
page dont le numéro de version change est réingérée, une page disparue est retirée.

Le client HTTP est construit via ``build_confluence_client``, monkeypatché à 100 %
dans les tests (aucun réseau).
"""

from __future__ import annotations

import base64
import re
from collections.abc import AsyncIterator
from html.parser import HTMLParser
from typing import Any, ClassVar

import httpx

from helixrag_core.connectors.base import DiscoveredItem
from helixrag_core.errors import AppError

CONFLUENCE_SLUG = "confluence"

_PAGE_LIMIT = 100


class ConfluenceConfigError(AppError):
    code = "source_config_invalid"
    status = 422
    default_message = "Configuration Confluence invalide"


class ConfluenceAuthError(AppError):
    code = "source_auth_failed"
    status = 502
    default_message = "Authentification Confluence refusée"


def _require(config: dict[str, Any], key: str) -> str:
    value = config.get(key)
    if not value or not isinstance(value, str):
        raise ConfluenceConfigError(f"Le champ « {key} » est requis.")
    return value


def _api_token(config: dict[str, Any]) -> str:
    creds = config.get("_credentials") or {}
    token = creds.get("api_token") if isinstance(creds, dict) else None
    if not token:
        raise ConfluenceConfigError(
            "Jeton API Confluence manquant (à saisir dans le formulaire)."
        )
    return str(token)


def _base_url(config: dict[str, Any]) -> str:
    return _require(config, "base_url").rstrip("/")


# ── Client HTTP ───────────────────────────────────────────────────────────────


def build_confluence_client(config: dict[str, Any]) -> httpx.Client:
    """Client REST authentifié basic email:api_token (monkeypatché en test)."""
    email = _require(config, "email")
    token = _api_token(config)
    raw = f"{email}:{token}".encode()
    header = "Basic " + base64.b64encode(raw).decode("ascii")
    return httpx.Client(
        base_url=_base_url(config),
        headers={"Authorization": header, "Accept": "application/json"},
        timeout=30.0,
        follow_redirects=True,
    )


def _raise_for_status(resp: httpx.Response) -> None:
    if resp.status_code in (401, 403):
        raise ConfluenceAuthError(
            "Accès Confluence refusé (email ou jeton API invalide/expiré, ou "
            "permissions insuffisantes sur l'espace)."
        )
    if resp.status_code >= 400:
        raise AppError(f"Erreur API Confluence {resp.status_code}.")


# ── Résolution de l'espace ────────────────────────────────────────────────────


def _space_id(client: httpx.Client, config: dict[str, Any]) -> str:
    space_key = _require(config, "space_key")
    resp = client.get("/wiki/api/v2/spaces", params={"keys": space_key})
    _raise_for_status(resp)
    results = resp.json().get("results", [])
    if not results:
        raise AppError(f"Espace Confluence introuvable : {space_key}")
    return str(results[0]["id"])


def _list_pages(client: httpx.Client, space_id: str) -> list[dict[str, Any]]:
    """Pages de l'espace (v2, pagination via _links.next), corps storage inclus."""
    pages: list[dict[str, Any]] = []
    url: str | None = f"/wiki/api/v2/spaces/{space_id}/pages"
    params: dict[str, Any] | None = {
        "body-format": "storage",
        "limit": _PAGE_LIMIT,
    }
    while url:
        resp = client.get(url, params=params)
        _raise_for_status(resp)
        payload = resp.json()
        pages.extend(payload.get("results", []))
        next_link = (payload.get("_links") or {}).get("next")
        if next_link:
            url = next_link  # lien relatif complet fourni par l'API
            params = None
        else:
            url = None
    return pages


def _page_body(page: dict[str, Any]) -> str:
    body = page.get("body") or {}
    storage = body.get("storage") or {}
    return str(storage.get("value", ""))


def _page_version(page: dict[str, Any]) -> int:
    version = page.get("version") or {}
    try:
        return int(version.get("number", 0))
    except (TypeError, ValueError):
        return 0


def _page_url(config: dict[str, Any], page: dict[str, Any]) -> str:
    links = page.get("_links") or {}
    webui = links.get("webui")
    if webui:
        return _base_url(config) + "/wiki" + str(webui)
    return _base_url(config)


def _slug_for(page_id: str) -> str:
    """Nom de fichier stable, reconstructible à la suppression (page_id seul)."""
    safe = re.sub(r"[^a-zA-Z0-9._-]+", "-", page_id).strip("-")
    return f"confluence-{safe or 'page'}.md"


# ── Conversion storage (XHTML) → markdown structuré ───────────────────────────


class _StorageParser(HTMLParser):
    """Parseur simple : titres, listes, paragraphes → markdown ; reste → texte."""

    _HEADINGS: ClassVar[dict[str, int]] = {
        "h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self._buf: list[str] = []
        self._heading: int | None = None
        self._list_stack: list[str] = []
        self._in_li = False

    def _flush(self, prefix: str = "") -> None:
        text = re.sub(r"[ \t]+", " ", "".join(self._buf)).strip()
        self._buf = []
        if text:
            self.out.append(prefix + text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._HEADINGS:
            self._flush()
            self._heading = self._HEADINGS[tag]
        elif tag in ("ul", "ol"):
            self._flush()
            self._list_stack.append(tag)
        elif tag == "li":
            self._flush()
            self._in_li = True
        elif tag in ("p", "br", "tr"):
            self._flush()

    def handle_endtag(self, tag: str) -> None:
        if tag in self._HEADINGS and self._heading is not None:
            self._flush("#" * self._heading + " ")
            self.out.append("")
            self._heading = None
        elif tag in ("ul", "ol"):
            if self._list_stack:
                self._list_stack.pop()
            self.out.append("")
        elif tag == "li":
            marker = "- "
            if self._list_stack and self._list_stack[-1] == "ol":
                marker = "1. "
            self._flush(marker)
            self._in_li = False
        elif tag == "p":
            self._flush()
            self.out.append("")

    def handle_data(self, data: str) -> None:
        self._buf.append(data)

    def result(self) -> str:
        self._flush()
        lines: list[str] = []
        blank = False
        for line in self.out:
            if line == "":
                if not blank and lines:
                    lines.append("")
                blank = True
            else:
                lines.append(line)
                blank = False
        return "\n".join(lines).strip()


def storage_to_markdown(storage_xhtml: str, title: str) -> str:
    """Convertit le corps storage Confluence en markdown structuré."""
    parser = _StorageParser()
    try:
        parser.feed(storage_xhtml or "")
    except Exception:
        # XHTML non convertible → texte brut propre (balises retirées).
        text = re.sub(r"<[^>]+>", " ", storage_xhtml or "")
        text = re.sub(r"\s+", " ", text).strip()
        return f"# {title}\n\n{text}\n"
    body = parser.result()
    return f"# {title}\n\n{body}\n" if body else f"# {title}\n"


class ConfluenceConnector:
    slug: ClassVar[str] = CONFLUENCE_SLUG
    title: ClassVar[str] = "Confluence"
    description: ClassVar[str] = "Synchroniser les pages d'un espace Confluence Cloud."
    config_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "required": ["base_url", "space_key", "email", "api_token"],
        "properties": {
            "base_url": {
                "type": "string",
                "title": "URL Confluence (https://xxx.atlassian.net)",
            },
            "space_key": {"type": "string", "title": "Clé de l'espace"},
            "email": {"type": "string", "title": "Email du compte"},
            "api_token": {
                "type": "string",
                "title": "Jeton API",
                "writeOnly": True,
            },
        },
    }

    def _item(self, config: dict[str, Any], page: dict[str, Any]) -> DiscoveredItem:
        page_id = str(page["id"])
        title = str(page.get("title", "")).strip() or page_id
        markdown = storage_to_markdown(_page_body(page), title)
        return DiscoveredItem(
            path=_slug_for(page_id),
            data=markdown.encode("utf-8"),
            meta={"location": _page_url(config, page), "page_id": page_id},
        )

    async def discover(self, config: dict[str, Any]) -> AsyncIterator[DiscoveredItem]:
        client = build_confluence_client(config)
        try:
            space_id = _space_id(client, config)
            for page in _list_pages(client, space_id):
                yield self._item(config, page)
        finally:
            client.close()

    async def fetch(self, config: dict[str, Any], path: str) -> bytes:
        client = build_confluence_client(config)
        try:
            space_id = _space_id(client, config)
            for page in _list_pages(client, space_id):
                page_id = str(page["id"])
                title = str(page.get("title", "")).strip() or page_id
                if _slug_for(page_id) == path:
                    return storage_to_markdown(_page_body(page), title).encode("utf-8")
            raise AppError(f"Page Confluence introuvable : {path}")
        finally:
            client.close()

    async def changes(
        self, config: dict[str, Any], cursor: dict[str, Any] | None
    ) -> tuple[list[DiscoveredItem], dict[str, Any]]:
        """Delta par version de page. Pages nouvelles/mises à jour → items ; pages
        disparues → suppression (``meta["deleted"]``).
        """
        previous: dict[str, int] = (cursor or {}).get("page_versions", {})
        client = build_confluence_client(config)
        try:
            space_id = _space_id(client, config)
            pages = _list_pages(client, space_id)
        finally:
            client.close()
        current: dict[str, int] = {}
        items: list[DiscoveredItem] = []
        for page in pages:
            page_id = str(page["id"])
            version = _page_version(page)
            current[page_id] = version
            if previous.get(page_id) != version:
                items.append(self._item(config, page))
        for page_id in previous:
            if page_id not in current:
                items.append(
                    DiscoveredItem(
                        path=_slug_for(page_id),
                        data=b"",
                        meta={"deleted": True, "page_id": page_id},
                    )
                )
        return items, {"page_versions": current}

    def map_permissions(self, config: dict[str, Any]) -> dict[str, Any]:
        return {}

    @staticmethod
    def cursor_summary(cursor: dict[str, Any] | None) -> str | None:
        if not cursor:
            return None
        count = len((cursor or {}).get("page_versions", {}))
        return f"{count} page(s) suivie(s)"
