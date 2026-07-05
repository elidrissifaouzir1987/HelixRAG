from conftest import bearer, create_user_api, login_token
from httpx import AsyncClient

COLLECTIONS = "/api/v1/collections"
USERS = "/api/v1/users"


async def test_member_cannot_administer(client: AsyncClient) -> None:
    admin_token = await login_token(client)
    await create_user_api(client, admin_token, email="membre@test.dev")
    member_token = await login_token(client, email="membre@test.dev")

    response = await client.get(USERS, headers=bearer(member_token))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"

    response = await client.post(
        COLLECTIONS, json={"name": "Interdit"}, headers=bearer(member_token)
    )
    assert response.status_code == 403


async def test_viewer_cannot_write(client: AsyncClient) -> None:
    admin_token = await login_token(client)
    await create_user_api(client, admin_token, email="viewer@test.dev", role="viewer")
    viewer_token = await login_token(client, email="viewer@test.dev")

    response = await client.post(
        COLLECTIONS, json={"name": "Interdit"}, headers=bearer(viewer_token)
    )
    assert response.status_code == 403


async def test_collection_visibility_via_api(client: AsyncClient) -> None:
    admin_token = await login_token(client)
    member = await create_user_api(client, admin_token, email="isole@test.dev")
    member_token = await login_token(client, email="isole@test.dev")

    created = await client.post(
        COLLECTIONS, json={"name": "Privée"}, headers=bearer(admin_token)
    )
    assert created.status_code == 201
    collection_id = created.json()["id"]

    # Non membre : liste vide + accès direct aux membres → 404 (pas 403)
    listed = await client.get(COLLECTIONS, headers=bearer(member_token))
    assert listed.status_code == 200 and listed.json() == []
    direct = await client.get(
        f"{COLLECTIONS}/{collection_id}/members", headers=bearer(member_token)
    )
    assert direct.status_code == 404
    assert direct.json()["error"]["code"] == "not_found"

    # Affectation → visible
    put = await client.put(
        f"{COLLECTIONS}/{collection_id}/members/{member['id']}",
        json={},
        headers=bearer(admin_token),
    )
    assert put.status_code == 204
    listed = await client.get(COLLECTIONS, headers=bearer(member_token))
    assert [c["id"] for c in listed.json()] == [collection_id]
    assert listed.json()[0]["member_count"] == 1


async def test_user_crud_and_last_admin_guard(client: AsyncClient) -> None:
    admin_token = await login_token(client)

    duplicate = await client.post(
        USERS,
        json={"email": "dup@test.dev", "password": "password-1234"},
        headers=bearer(admin_token),
    )
    assert duplicate.status_code == 201
    duplicate = await client.post(
        USERS,
        json={"email": "dup@test.dev", "password": "password-1234"},
        headers=bearer(admin_token),
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "email_taken"

    me = await client.get("/api/v1/auth/me", headers=bearer(admin_token))
    admin_id = me.json()["id"]
    demote = await client.patch(
        f"{USERS}/{admin_id}", json={"role": "member"}, headers=bearer(admin_token)
    )
    assert demote.status_code == 409
    assert demote.json()["error"]["code"] == "last_admin"


async def test_duplicate_collection_name_via_api(client: AsyncClient) -> None:
    admin_token = await login_token(client)
    first = await client.post(COLLECTIONS, json={"name": "Nom"}, headers=bearer(admin_token))
    assert first.status_code == 201
    second = await client.post(COLLECTIONS, json={"name": "Nom"}, headers=bearer(admin_token))
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "name_taken"


async def test_deactivated_user_loses_access(client: AsyncClient) -> None:
    admin_token = await login_token(client)
    user = await create_user_api(client, admin_token, email="parti@test.dev")
    user_token = await login_token(client, email="parti@test.dev")

    patched = await client.patch(
        f"{USERS}/{user['id']}", json={"is_active": False}, headers=bearer(admin_token)
    )
    assert patched.status_code == 200

    # L'access token encore valide est refusé dès la prochaine requête authentifiée.
    response = await client.get("/api/v1/auth/me", headers=bearer(user_token))
    assert response.status_code == 401
