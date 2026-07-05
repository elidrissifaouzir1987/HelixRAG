"""Connecteur SharePoint — 100 % mocké (US3, T012, R4).

Aucune requête réseau : msal (acquire_token) et le client Graph (httpx) sont
monkeypatchés. On vérifie la découverte d'une bibliothèque simulée, le delta par
delta_link, les erreurs 401/403 actionnables, et surtout que le secret client
n'apparaît JAMAIS dans un message d'erreur ou un log. La validation live attend un
tenant réel.
"""

from __future__ import annotations

from typing import Any

import pytest

from helixrag_core.connectors import sharepoint
from helixrag_core.connectors.sharepoint import (
    SharePointAuthError,
    SharePointConnector,
)
from helixrag_core.errors import AppError

SECRET = "super-secret-value-42"


class _FakeResponse:
    def __init__(self, status_code: int, json_data: Any = None, content: bytes = b"") -> None:
        self.status_code = status_code
        self._json = json_data if json_data is not None else {}
        self.content = content

    def json(self) -> Any:
        return self._json

    @property
    def request(self) -> Any:
        class _R:
            url = type("U", (), {"path": "/x"})()

        return _R()


class _FakeClient:
    """Client Graph simulé : routes sites/drives/delta/content."""

    def __init__(self, *, delta_pages: list[dict[str, Any]] | None = None) -> None:
        self.closed = False
        self.delta_pages = delta_pages or []
        self._delta_call = 0
        # Défaut : découverte initiale.
        self.initial_items: list[dict[str, Any]] = []
        self.blobs: dict[str, bytes] = {}
        self.auth_error = False

    def get(self, url: str, **_kwargs: Any) -> _FakeResponse:
        if self.auth_error and "/content" in url:
            return _FakeResponse(403)
        if "/content" in url:
            item_id = url.split("/items/")[1].split("/content")[0]
            return _FakeResponse(200, content=self.blobs.get(item_id, b"binary"))
        if url.startswith("/sites/") and url.endswith("/drives"):
            return _FakeResponse(200, {"value": [{"id": "drive-1", "name": "Documents"}]})
        if url.startswith("/sites/"):
            return _FakeResponse(200, {"id": "site-1"})
        if "delta-2" in url:
            # Second appel (delta persisté) : renvoie le delta incrémental.
            self._delta_call += 1
            return _FakeResponse(
                200,
                {"value": self.delta_pages, "@odata.deltaLink": "https://graph/delta-3"},
            )
        if "/root/delta" in url:
            # Découverte initiale : renvoie initial_items + delta link.
            return _FakeResponse(
                200,
                {"value": self.initial_items, "@odata.deltaLink": "https://graph/delta-2"},
            )
        return _FakeResponse(404)

    def close(self) -> None:
        self.closed = True


def _config() -> dict[str, Any]:
    return {
        "tenant_id": "tenant",
        "client_id": "client",
        "site_url": "https://contoso.sharepoint.com/sites/eng",
        "_credentials": {"client_secret": SECRET},
    }


def _install(monkeypatch: pytest.MonkeyPatch, client: _FakeClient) -> None:
    monkeypatch.setattr(sharepoint, "acquire_token", lambda config: "TOKEN")
    monkeypatch.setattr(sharepoint, "build_graph_client", lambda token: client)


async def test_discover_lists_supported_files(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _FakeClient()
    client.initial_items = [
        {
            "id": "i1",
            "name": "rapport.docx",
            "file": {},
            "webUrl": "https://contoso/rapport",
            "parentReference": {"path": "/drive/root:/Dossier"},
        },
        {"id": "i2", "name": "image.png", "file": {}, "webUrl": "u"},
        {"id": "i3", "name": "archive.zip", "file": {}},  # non supporté → ignoré
        {"id": "f1", "name": "SousDossier", "folder": {}},  # dossier → ignoré
    ]
    client.blobs = {"i1": b"docx", "i2": b"png"}
    _install(monkeypatch, client)

    items = [item async for item in SharePointConnector().discover(_config())]
    paths = {i.path for i in items}
    assert "Dossier/rapport.docx" in paths
    assert any(i.path == "image.png" for i in items)
    assert not any("archive.zip" in p for p in paths)
    assert client.closed


async def test_changes_bootstrap_then_delta(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _FakeClient()
    client.initial_items = [
        {"id": "i1", "name": "a.md", "file": {}, "webUrl": "u1"},
    ]
    client.blobs = {"i1": b"# A", "i2": b"# B"}
    _install(monkeypatch, client)
    connector = SharePointConnector()

    items, cursor = await connector.changes(_config(), None)
    assert cursor["delta_link"] == "https://graph/delta-2"
    assert any(i.path == "a.md" for i in items)

    # Delta : un fichier modifié + un supprimé.
    client.delta_pages = [
        {"id": "i2", "name": "b.md", "file": {}, "webUrl": "u2"},
        {"id": "i9", "name": "old.md", "deleted": {"state": "deleted"}},
    ]
    items2, _cursor2 = await connector.changes(_config(), cursor)
    by_path = {i.path: i for i in items2}
    assert "b.md" in by_path
    deleted = [i for i in items2 if i.meta.get("deleted")]
    assert len(deleted) == 1


async def test_auth_error_is_actionable_without_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _FakeClient()
    client.initial_items = [{"id": "i1", "name": "a.md", "file": {}, "webUrl": "u"}]
    client.auth_error = True
    _install(monkeypatch, client)

    with pytest.raises((SharePointAuthError, AppError)) as excinfo:
        [item async for item in SharePointConnector().discover(_config())]
    msg = str(excinfo.value)
    assert "refusé" in msg or "permissions" in msg
    assert SECRET not in msg


async def test_token_failure_never_leaks_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """acquire_token réel avec un msal simulé qui échoue : le secret ne fuit pas."""

    class _FailingApp:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        def acquire_token_for_client(self, scopes: Any) -> dict[str, Any]:
            return {"error": "invalid_client", "error_description": "bad creds"}

    import msal

    monkeypatch.setattr(msal, "ConfidentialClientApplication", _FailingApp)
    with pytest.raises(SharePointAuthError) as excinfo:
        sharepoint.acquire_token(_config())
    msg = str(excinfo.value)
    assert "jeton" in msg.lower()
    assert SECRET not in msg
