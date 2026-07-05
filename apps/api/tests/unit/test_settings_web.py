"""Réglages web (005, T003) : RBAC, write-only (clé Brave jamais relue), /test."""

from __future__ import annotations

import httpx
import pytest
from conftest import bearer, create_user_api, login_token

pytestmark = pytest.mark.asyncio


async def test_get_web_settings_default_admin(client: httpx.AsyncClient) -> None:
    admin = await login_token(client)
    resp = await client.get("/api/v1/settings/web", headers=bearer(admin))
    assert resp.status_code == 200
    body = resp.json()
    assert body["provider"] == "none"
    assert body["has_brave_key"] is False
    assert "brave_api_key" not in body
    # Défaut 0.0 : bascule auto seulement si le corpus n'a rien retenu.
    assert body["confidence_threshold"] == pytest.approx(0.0)
    assert body["max_results"] == 5


async def test_rbac_member_forbidden(client: httpx.AsyncClient) -> None:
    admin = await login_token(client)
    await create_user_api(client, admin, email="webmember@test.dev")
    member = await login_token(client, "webmember@test.dev")

    assert (
        await client.get("/api/v1/settings/web", headers=bearer(member))
    ).status_code == 403
    resp = await client.put(
        "/api/v1/settings/web",
        json={"provider": "searxng", "searxng_url": "https://searx.test"},
        headers=bearer(member),
    )
    assert resp.status_code == 403
    assert (
        await client.post("/api/v1/settings/web/test", headers=bearer(member))
    ).status_code == 403


async def test_put_searxng_and_readback(client: httpx.AsyncClient) -> None:
    admin = await login_token(client)
    resp = await client.put(
        "/api/v1/settings/web",
        json={"provider": "searxng", "searxng_url": "https://searx.test"},
        headers=bearer(admin),
    )
    assert resp.status_code == 204
    body = (await client.get("/api/v1/settings/web", headers=bearer(admin))).json()
    assert body["provider"] == "searxng"
    assert body["searxng_url"] == "https://searx.test"
    assert body["has_brave_key"] is False


async def test_put_brave_key_is_write_only(client: httpx.AsyncClient) -> None:
    admin = await login_token(client)
    resp = await client.put(
        "/api/v1/settings/web",
        json={"provider": "brave", "brave_api_key": "brave-super-secret-xyz"},
        headers=bearer(admin),
    )
    assert resp.status_code == 204
    # La clé n'apparaît jamais en lecture, seul has_brave_key est vrai.
    get = await client.get("/api/v1/settings/web", headers=bearer(admin))
    assert "brave-super-secret-xyz" not in get.text
    assert get.json()["has_brave_key"] is True
    assert get.json()["provider"] == "brave"


async def test_invalid_provider_422(client: httpx.AsyncClient) -> None:
    admin = await login_token(client)
    resp = await client.put(
        "/api/v1/settings/web",
        json={"provider": "bogus"},
        headers=bearer(admin),
    )
    assert resp.status_code == 422


async def test_test_endpoint_no_provider(client: httpx.AsyncClient) -> None:
    admin = await login_token(client)
    resp = await client.post("/api/v1/settings/web/test", headers=bearer(admin))
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert body["results"] == 0
    assert body["provider"] == "none"


async def test_test_endpoint_runs_real_search(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    admin = await login_token(client)
    await client.put(
        "/api/v1/settings/web",
        json={"provider": "searxng", "searxng_url": "https://searx.test"},
        headers=bearer(admin),
    )

    class _Client:
        def __init__(self, **_kw) -> None: ...
        async def __aenter__(self) -> _Client:
            return self
        async def __aexit__(self, *exc) -> None:
            return None
        async def get(self, url, *, params=None, headers=None) -> httpx.Response:
            return httpx.Response(
                200,
                json={"results": [{"url": "https://a.test", "title": "A", "content": "c"}]},
                request=httpx.Request("GET", url),
            )

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: _Client(**kw))
    resp = await client.post("/api/v1/settings/web/test", headers=bearer(admin))
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["results"] == 1
    assert body["provider"] == "searxng"
