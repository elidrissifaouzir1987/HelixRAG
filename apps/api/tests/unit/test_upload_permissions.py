"""Permissions du dépôt manuel (T016, contrat api.md).

Membre de la collection requis : viewer global → 403 ; collection non visible → 404.
"""

from conftest import bearer, create_user_api, login_token
from httpx import AsyncClient


async def _create_collection(client: AsyncClient, token: str, name: str = "Coll") -> str:
    resp = await client.post(
        "/api/v1/collections", json={"name": name}, headers=bearer(token)
    )
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


def _files() -> list[tuple[str, tuple[str, bytes, str]]]:
    return [("files", ("sample.txt", b"contenu texte", "text/plain"))]


async def test_viewer_cannot_upload(client: AsyncClient) -> None:
    admin_token = await login_token(client)
    collection_id = await _create_collection(client, admin_token)
    viewer = await create_user_api(
        client, admin_token, email="viewer-up@test.dev", role="viewer"
    )
    # Le viewer est membre de la collection mais reste en lecture seule.
    await client.put(
        f"/api/v1/collections/{collection_id}/members/{viewer['id']}",
        json={},
        headers=bearer(admin_token),
    )
    viewer_token = await login_token(client, email="viewer-up@test.dev")

    resp = await client.post(
        "/api/v1/uploads",
        data={"collection_id": collection_id},
        files=_files(),
        headers=bearer(viewer_token),
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "forbidden"


async def test_upload_to_invisible_collection_is_404(client: AsyncClient) -> None:
    admin_token = await login_token(client)
    collection_id = await _create_collection(client, admin_token, "Privée")
    await create_user_api(client, admin_token, email="etranger@test.dev")
    member_token = await login_token(client, email="etranger@test.dev")

    resp = await client.post(
        "/api/v1/uploads",
        data={"collection_id": collection_id},
        files=_files(),
        headers=bearer(member_token),
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"
