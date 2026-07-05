"""Connecteur Google Drive — 100 % mocké (US3, T028, R8).

Aucune requête réseau : le service googleapiclient et le flow OAuth sont
monkeypatchés. On vérifie l'échange de code (tokens chiffrés stockés), discover /
changes via l'API Drive simulée (dont l'export docx d'un Google Doc), et la route
POST /sources/{id}/gdrive/authorize. La validation live attend un compte réel.
"""

from __future__ import annotations

from typing import Any

import pytest
from conftest import bearer, login_token
from httpx import AsyncClient

from helixrag_core.connectors import gdrive


class _FakeExecute:
    def __init__(self, result: Any) -> None:
        self._result = result

    def execute(self) -> Any:
        return self._result


class _FakeFiles:
    def __init__(self, service: _FakeDriveService) -> None:
        self._s = service

    def list(self, **_kwargs: Any) -> _FakeExecute:
        return _FakeExecute({"files": self._s.files_data, "nextPageToken": None})

    def get_media(self, fileId: str) -> _FakeExecute:
        return _FakeExecute(self._s.blobs.get(fileId, b"binary"))

    def export(self, fileId: str, mimeType: str) -> _FakeExecute:
        return _FakeExecute(self._s.blobs.get(fileId, b"exported-docx"))


class _FakeChanges:
    def __init__(self, service: _FakeDriveService) -> None:
        self._s = service

    def getStartPageToken(self) -> _FakeExecute:
        return _FakeExecute({"startPageToken": "TOK1"})

    def list(self, **_kwargs: Any) -> _FakeExecute:
        return _FakeExecute(
            {
                "changes": self._s.changes_data,
                "newStartPageToken": "TOK2",
                "nextPageToken": None,
            }
        )


class _FakeDriveService:
    def __init__(self) -> None:
        self.files_data: list[dict[str, Any]] = []
        self.changes_data: list[dict[str, Any]] = []
        self.blobs: dict[str, bytes] = {}

    def files(self) -> _FakeFiles:
        return _FakeFiles(self)

    def changes(self) -> _FakeChanges:
        return _FakeChanges(self)


def _make_service() -> _FakeDriveService:
    svc = _FakeDriveService()
    svc.files_data = [
        {"id": "f1", "name": "notes.txt", "mimeType": "text/plain"},
        {
            "id": "f2",
            "name": "Rapport",
            "mimeType": "application/vnd.google-apps.document",
        },
    ]
    svc.blobs = {"f1": b"contenu texte", "f2": b"docx-bytes"}
    return svc


async def test_discover_downloads_and_exports(monkeypatch: pytest.MonkeyPatch) -> None:
    svc = _make_service()
    monkeypatch.setattr(gdrive, "build_drive_service", lambda creds: svc)
    connector = gdrive.GDriveConnector()
    config = {"_credentials": {"token": "x"}}

    items = [item async for item in connector.discover(config)]
    paths = {item.path for item in items}
    # Le Google Doc est exporté en .docx.
    assert paths == {"notes.txt", "Rapport.docx"}


async def test_changes_bootstrap_then_delta(monkeypatch: pytest.MonkeyPatch) -> None:
    svc = _make_service()
    monkeypatch.setattr(gdrive, "build_drive_service", lambda creds: svc)
    connector = gdrive.GDriveConnector()
    config = {"_credentials": {"token": "x"}}

    # Amorçage : découverte complète + page token.
    items, cursor = await connector.changes(config, None)
    assert len(items) == 2
    assert cursor["page_token"] == "TOK1"

    # Delta : un fichier modifié, un supprimé.
    svc.changes_data = [
        {
            "fileId": "f1",
            "removed": False,
            "file": {"id": "f1", "name": "notes.txt", "mimeType": "text/plain"},
        },
        {"fileId": "f9", "removed": True, "file": None},
    ]
    items2, cursor2 = await connector.changes(config, cursor)
    assert cursor2["page_token"] == "TOK2"
    by_path = {i.path: i for i in items2}
    assert "notes.txt" in by_path
    deleted = [i for i in items2 if i.meta.get("deleted")]
    assert len(deleted) == 1


async def test_authorize_route_stores_tokens(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # exchange_code mocké → pas de réseau.
    monkeypatch.setattr(
        gdrive,
        "exchange_code",
        lambda config, code: {
            "token": "ACCESS",
            "refresh_token": "REFRESH",
            "token_uri": "https://oauth2.googleapis.com/token",
            "client_id": config["client_id"],
            "client_secret": config["client_secret"],
            "scopes": gdrive.SCOPES,
        },
    )
    # authorize_url mocké pour l'affichage SourceOut (évite tout réseau).
    monkeypatch.setattr(gdrive, "authorize_url", lambda config: "https://auth.example/x")

    token = await login_token(client)
    coll = await client.post(
        "/api/v1/collections", json={"name": "Drive"}, headers=bearer(token)
    )
    collection_id = coll.json()["id"]

    create = await client.post(
        "/api/v1/sources",
        json={
            "connector_slug": "gdrive",
            "name": "Mon Drive",
            "collection_id": collection_id,
            "config": {"client_id": "cid", "client_secret": "csecret"},
        },
        headers=bearer(token),
    )
    assert create.status_code == 201, create.text
    source = create.json()
    # Secret expurgé + URL d'autorisation exposée tant que non autorisé.
    assert source["config"]["client_secret"] == "••••"
    assert source["config"]["authorize_url"] == "https://auth.example/x"

    authorize = await client.post(
        f"/api/v1/sources/{source['id']}/gdrive/authorize",
        json={"code": "OAUTH_CODE"},
        headers=bearer(token),
    )
    assert authorize.status_code == 200, authorize.text
    # Une fois autorisé, plus d'URL d'autorisation exposée.
    assert "authorize_url" not in authorize.json()["config"]


async def test_authorize_wrong_connector_rejected(
    client: AsyncClient, tmp_path: Any
) -> None:
    token = await login_token(client)
    coll = await client.post(
        "/api/v1/collections", json={"name": "X"}, headers=bearer(token)
    )
    collection_id = coll.json()["id"]
    folder = tmp_path / "f"
    folder.mkdir()
    create = await client.post(
        "/api/v1/sources",
        json={
            "connector_slug": "folder",
            "name": "F",
            "collection_id": collection_id,
            "config": {"path": str(folder)},
        },
        headers=bearer(token),
    )
    source_id = create.json()["id"]
    resp = await client.post(
        f"/api/v1/sources/{source_id}/gdrive/authorize",
        json={"code": "x"},
        headers=bearer(token),
    )
    assert resp.status_code == 422
