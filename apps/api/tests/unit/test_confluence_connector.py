"""Connecteur Confluence — 100 % mocké (US3, T013, R4).

Aucune requête réseau : le client REST (httpx) est monkeypatché. On vérifie la
découverte des pages d'un espace, la conversion storage→markdown structuré, le
delta par version de page, l'erreur 401 actionnable et l'absence de fuite du jeton.
"""

from __future__ import annotations

from typing import Any

import pytest

from helixrag_core.connectors import confluence
from helixrag_core.connectors.confluence import (
    ConfluenceAuthError,
    ConfluenceConnector,
    storage_to_markdown,
)

TOKEN = "confluence-api-token-secret"


class _FakeResponse:
    def __init__(self, status_code: int, json_data: Any) -> None:
        self.status_code = status_code
        self._json = json_data

    def json(self) -> Any:
        return self._json


class _FakeClient:
    def __init__(self, pages: list[dict[str, Any]], *, auth_error: bool = False) -> None:
        self.pages = pages
        self.auth_error = auth_error
        self.closed = False

    def get(self, url: str, params: Any = None, **_kwargs: Any) -> _FakeResponse:
        if self.auth_error:
            return _FakeResponse(401, {})
        if url.endswith("/spaces"):
            return _FakeResponse(200, {"results": [{"id": "space-1", "key": "ENG"}]})
        if "/pages" in url:
            return _FakeResponse(200, {"results": self.pages, "_links": {}})
        return _FakeResponse(404, {})

    def close(self) -> None:
        self.closed = True


def _config() -> dict[str, Any]:
    return {
        "base_url": "https://acme.atlassian.net",
        "space_key": "ENG",
        "email": "admin@acme.com",
        "_credentials": {"api_token": TOKEN},
    }


def _page(pid: str, title: str, body: str, version: int) -> dict[str, Any]:
    return {
        "id": pid,
        "title": title,
        "version": {"number": version},
        "body": {"storage": {"value": body}},
        "_links": {"webui": f"/spaces/ENG/pages/{pid}"},
    }


def _install(monkeypatch: pytest.MonkeyPatch, client: _FakeClient) -> None:
    monkeypatch.setattr(confluence, "build_confluence_client", lambda config: client)


def test_storage_to_markdown_structure() -> None:
    xhtml = (
        "<h1>Titre</h1><p>Un paragraphe avec du <strong>gras</strong>.</p>"
        "<h2>Section</h2><ul><li>un</li><li>deux</li></ul>"
        "<ol><li>premier</li></ol>"
    )
    md = storage_to_markdown(xhtml, "Ma Page")
    assert md.startswith("# Ma Page")
    assert "# Titre" in md
    assert "## Section" in md
    assert "- un" in md and "- deux" in md
    assert "1. premier" in md


def test_storage_malformed_falls_back_to_plain_text() -> None:
    md = storage_to_markdown("<p>Texte <inconnu attr=</p", "P")
    # Pas d'exception ; du texte propre est produit.
    assert "Texte" in md
    assert md.startswith("# P")


async def test_discover_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _FakeClient(
        [
            _page("1", "Accueil", "<h1>Bienvenue</h1><p>Corps.</p>", 1),
            _page("2", "Guide", "<p>Étapes.</p>", 3),
        ]
    )
    _install(monkeypatch, client)

    items = [item async for item in ConfluenceConnector().discover(_config())]
    assert len(items) == 2
    assert all(i.path.endswith(".md") for i in items)
    accueil = next(i for i in items if "1" in i.path)
    assert accueil.meta["location"].startswith("https://acme.atlassian.net/wiki")
    assert b"# Accueil" in accueil.data


async def test_changes_delta_by_version(monkeypatch: pytest.MonkeyPatch) -> None:
    connector = ConfluenceConnector()
    client = _FakeClient(
        [
            _page("1", "A", "<p>v1</p>", 1),
            _page("2", "B", "<p>v1</p>", 1),
        ]
    )
    _install(monkeypatch, client)

    items, cursor = await connector.changes(_config(), None)
    assert len(items) == 2
    assert cursor["page_versions"] == {"1": 1, "2": 1}

    # Page 1 mise à jour (v2), page 2 disparue, page 3 nouvelle.
    client.pages = [
        _page("1", "A", "<p>v2</p>", 2),
        _page("3", "C", "<p>neuf</p>", 1),
    ]
    items2, cursor2 = await connector.changes(_config(), cursor)
    updated = {i.meta.get("page_id") for i in items2 if not i.meta.get("deleted")}
    deleted = [i for i in items2 if i.meta.get("deleted")]
    assert "1" in updated and "3" in updated
    assert len(deleted) == 1 and deleted[0].meta["page_id"] == "2"
    assert cursor2["page_versions"] == {"1": 2, "3": 1}


async def test_auth_error_actionable_without_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _FakeClient([], auth_error=True)
    _install(monkeypatch, client)
    with pytest.raises(ConfluenceAuthError) as excinfo:
        [item async for item in ConfluenceConnector().discover(_config())]
    msg = str(excinfo.value)
    assert "refusé" in msg
    assert TOKEN not in msg
