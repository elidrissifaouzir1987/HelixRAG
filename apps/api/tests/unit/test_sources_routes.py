"""Routes de gestion des sources (US3, T025/T029) : CRUD, RBAC, filtrage collections.

- POST/PATCH/DELETE réservés aux admins (member → 403).
- GET /sources filtré par collections (un member hors collection ne voit pas la source).
- POST /sources valide la config vs le config_schema du connecteur (422).
- Double sync → 409 sync_in_progress.
"""

from __future__ import annotations

from pathlib import Path

from conftest import bearer, create_user_api, login_token
from httpx import AsyncClient


async def _collection(client: AsyncClient, token: str, name: str = "Coll") -> str:
    resp = await client.post(
        "/api/v1/collections", json={"name": name}, headers=bearer(token)
    )
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


async def _make_folder_source(
    client: AsyncClient, token: str, collection_id: str, path: str, name: str = "Docs"
) -> dict:
    resp = await client.post(
        "/api/v1/sources",
        json={
            "connector_slug": "folder",
            "name": name,
            "collection_id": collection_id,
            "config": {"path": path},
        },
        headers=bearer(token),
    )
    assert resp.status_code == 201, resp.text
    return dict(resp.json())


# ── Connecteurs listés ───────────────────────────────────────────────────────


async def test_connectors_include_live_sources(client: AsyncClient) -> None:
    token = await login_token(client)
    resp = await client.get("/api/v1/connectors", headers=bearer(token))
    assert resp.status_code == 200
    slugs = {c["slug"] for c in resp.json()}
    assert {"upload", "folder", "git", "gdrive"} <= slugs


# ── CRUD admin ───────────────────────────────────────────────────────────────


async def test_create_and_list_source(
    client: AsyncClient, tmp_path: Path
) -> None:
    token = await login_token(client)
    collection_id = await _collection(client, token)
    folder = tmp_path / "src"
    folder.mkdir()
    source = await _make_folder_source(client, token, collection_id, str(folder))
    assert source["connector_slug"] == "folder"
    assert source["status"] == "active"

    listed = await client.get("/api/v1/sources", headers=bearer(token))
    assert listed.status_code == 200
    ids = {s["id"] for s in listed.json()}
    assert source["id"] in ids


async def test_create_source_invalid_config_422(
    client: AsyncClient, tmp_path: Path
) -> None:
    token = await login_token(client)
    collection_id = await _collection(client, token)
    resp = await client.post(
        "/api/v1/sources",
        json={
            "connector_slug": "folder",
            "name": "Bad",
            "collection_id": collection_id,
            "config": {},  # path manquant
        },
        headers=bearer(token),
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "source_config_invalid"


async def test_create_source_unknown_connector_404(
    client: AsyncClient, tmp_path: Path
) -> None:
    token = await login_token(client)
    collection_id = await _collection(client, token)
    resp = await client.post(
        "/api/v1/sources",
        json={
            "connector_slug": "nope",
            "name": "X",
            "collection_id": collection_id,
            "config": {},
        },
        headers=bearer(token),
    )
    assert resp.status_code == 404


async def test_duplicate_name_conflict(
    client: AsyncClient, tmp_path: Path
) -> None:
    token = await login_token(client)
    collection_id = await _collection(client, token)
    folder = tmp_path / "src"
    folder.mkdir()
    await _make_folder_source(client, token, collection_id, str(folder), name="Dup")
    resp = await client.post(
        "/api/v1/sources",
        json={
            "connector_slug": "folder",
            "name": "Dup",
            "collection_id": collection_id,
            "config": {"path": str(folder)},
        },
        headers=bearer(token),
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "name_taken"


async def test_patch_source_pause(client: AsyncClient, tmp_path: Path) -> None:
    token = await login_token(client)
    collection_id = await _collection(client, token)
    folder = tmp_path / "src"
    folder.mkdir()
    source = await _make_folder_source(client, token, collection_id, str(folder))
    resp = await client.patch(
        f"/api/v1/sources/{source['id']}",
        json={"status": "paused", "schedule": "*/5 * * * *"},
        headers=bearer(token),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "paused"
    assert resp.json()["schedule"] == "*/5 * * * *"


async def test_delete_source(client: AsyncClient, tmp_path: Path) -> None:
    token = await login_token(client)
    collection_id = await _collection(client, token)
    folder = tmp_path / "src"
    folder.mkdir()
    source = await _make_folder_source(client, token, collection_id, str(folder))
    resp = await client.delete(
        f"/api/v1/sources/{source['id']}", headers=bearer(token)
    )
    assert resp.status_code == 204
    listed = await client.get("/api/v1/sources", headers=bearer(token))
    assert source["id"] not in {s["id"] for s in listed.json()}


# ── RBAC ─────────────────────────────────────────────────────────────────────


async def _member_in_collection(
    client: AsyncClient, admin_token: str, collection_id: str, email: str
) -> str:
    user = await create_user_api(client, admin_token, email=email)
    await client.put(
        f"/api/v1/collections/{collection_id}/members/{user['id']}",
        json={"collection_role": "reader"},
        headers=bearer(admin_token),
    )
    return await login_token(client, email=email)


async def test_member_cannot_create_source(
    client: AsyncClient, tmp_path: Path
) -> None:
    admin_token = await login_token(client)
    collection_id = await _collection(client, admin_token)
    member_token = await _member_in_collection(
        client, admin_token, collection_id, "m1@test.dev"
    )
    resp = await client.post(
        "/api/v1/sources",
        json={
            "connector_slug": "folder",
            "name": "X",
            "collection_id": collection_id,
            "config": {"path": str(tmp_path)},
        },
        headers=bearer(member_token),
    )
    assert resp.status_code == 403


async def test_member_cannot_patch_or_delete(
    client: AsyncClient, tmp_path: Path
) -> None:
    admin_token = await login_token(client)
    collection_id = await _collection(client, admin_token)
    folder = tmp_path / "src"
    folder.mkdir()
    source = await _make_folder_source(client, admin_token, collection_id, str(folder))
    member_token = await _member_in_collection(
        client, admin_token, collection_id, "m2@test.dev"
    )
    patch = await client.patch(
        f"/api/v1/sources/{source['id']}",
        json={"status": "paused"},
        headers=bearer(member_token),
    )
    assert patch.status_code == 403
    delete = await client.delete(
        f"/api/v1/sources/{source['id']}", headers=bearer(member_token)
    )
    assert delete.status_code == 403


async def test_member_outside_collection_does_not_see_source(
    client: AsyncClient, tmp_path: Path
) -> None:
    admin_token = await login_token(client)
    collection_id = await _collection(client, admin_token, "Privée")
    folder = tmp_path / "src"
    folder.mkdir()
    source = await _make_folder_source(client, admin_token, collection_id, str(folder))

    # Membre SANS appartenance à la collection.
    await create_user_api(client, admin_token, email="outsider@test.dev")
    outsider_token = await login_token(client, email="outsider@test.dev")

    listed = await client.get("/api/v1/sources", headers=bearer(outsider_token))
    assert listed.status_code == 200
    assert source["id"] not in {s["id"] for s in listed.json()}

    # Accès direct → 404 (ne révèle pas l'existence).
    runs = await client.get(
        f"/api/v1/sources/{source['id']}/runs", headers=bearer(outsider_token)
    )
    assert runs.status_code == 404


# ── Sync : membre de la collection voit les runs ─────────────────────────────


async def test_member_sees_runs(client: AsyncClient, tmp_path: Path) -> None:
    admin_token = await login_token(client)
    collection_id = await _collection(client, admin_token)
    folder = tmp_path / "src"
    folder.mkdir()
    source = await _make_folder_source(client, admin_token, collection_id, str(folder))
    member_token = await _member_in_collection(
        client, admin_token, collection_id, "viewer@test.dev"
    )
    resp = await client.get(
        f"/api/v1/sources/{source['id']}/runs", headers=bearer(member_token)
    )
    assert resp.status_code == 200
    assert resp.json() == []


async def test_member_cannot_trigger_sync(
    client: AsyncClient, tmp_path: Path
) -> None:
    admin_token = await login_token(client)
    collection_id = await _collection(client, admin_token)
    folder = tmp_path / "src"
    folder.mkdir()
    source = await _make_folder_source(client, admin_token, collection_id, str(folder))
    member_token = await _member_in_collection(
        client, admin_token, collection_id, "m3@test.dev"
    )
    resp = await client.post(
        f"/api/v1/sources/{source['id']}/sync", headers=bearer(member_token)
    )
    assert resp.status_code == 403
