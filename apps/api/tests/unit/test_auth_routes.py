from conftest import ADMIN_EMAIL, ADMIN_PASSWORD, bearer, login_token
from httpx import AsyncClient

LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/auth/me"


async def test_login_sets_cookie_and_returns_token(client: AsyncClient) -> None:
    response = await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert response.status_code == 200
    body = response.json()
    assert body["access_token"]
    assert body["user"]["role"] == "admin"
    assert "password" not in str(body).lower() or "password_hash" not in body["user"]
    assert client.cookies.get("helixrag_refresh")


async def test_login_invalid_credentials_generic(client: AsyncClient) -> None:
    response = await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": "mauvais-mdp"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"


async def test_login_rate_limited_after_five_attempts(client: AsyncClient) -> None:
    for _ in range(5):
        await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": "mauvais-mdp"})
    response = await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": "mauvais-mdp"})
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"


async def test_oversized_password_rejected(client: AsyncClient) -> None:
    response = await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": "x" * 2000})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


async def test_refresh_flow_and_logout(client: AsyncClient) -> None:
    await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    first_cookie = client.cookies.get("helixrag_refresh")

    response = await client.post(REFRESH)
    assert response.status_code == 200
    assert client.cookies.get("helixrag_refresh") != first_cookie

    response = await client.post(LOGOUT)
    assert response.status_code == 204

    response = await client.post(REFRESH)
    assert response.status_code == 401


async def test_refresh_without_cookie_rejected(client: AsyncClient) -> None:
    response = await client.post(REFRESH)
    assert response.status_code == 401


async def test_me_requires_token(client: AsyncClient) -> None:
    response = await client.get(ME)
    assert response.status_code == 401

    token = await login_token(client)
    response = await client.get(ME, headers=bearer(token))
    assert response.status_code == 200
    assert response.json()["email"] == ADMIN_EMAIL


async def test_protected_route_requires_auth(client: AsyncClient) -> None:
    response = await client.get("/api/v1/collections")
    assert response.status_code == 401


async def test_health_public(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["database"] is True
    assert body["checks"]["redis"] is None
