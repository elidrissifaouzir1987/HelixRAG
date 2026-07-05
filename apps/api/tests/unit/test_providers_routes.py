"""Routes providers : write-only (la clé n'est jamais relue), RBAC, /models."""

from __future__ import annotations

import pytest
from conftest import bearer, create_user_api, login_token
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


async def test_put_provider_is_write_only(client: AsyncClient) -> None:
    admin = await login_token(client)
    resp = await client.put(
        "/api/v1/providers/anthropic",
        json={"api_key": "sk-super-secret-value-123"},
        headers=bearer(admin),
    )
    assert resp.status_code == 204

    # GET /providers ne renvoie JAMAIS la clé, seulement le statut.
    resp = await client.get("/api/v1/providers", headers=bearer(admin))
    assert resp.status_code == 200
    body = resp.json()
    entry = next(p for p in body if p["provider"] == "anthropic")
    assert entry["status"] == "unverified"
    assert "api_key" not in entry and "encrypted_key" not in entry
    assert "sk-super-secret-value-123" not in resp.text


async def test_provider_rbac_member_forbidden(client: AsyncClient) -> None:
    admin = await login_token(client)
    await create_user_api(client, admin, email="notadmin@test.dev")
    member = await login_token(client, "notadmin@test.dev")

    # Un non-admin ne peut ni lister ni écrire les providers.
    assert (await client.get("/api/v1/providers", headers=bearer(member))).status_code == 403
    resp = await client.put(
        "/api/v1/providers/openai",
        json={"api_key": "sk-x"},
        headers=bearer(member),
    )
    assert resp.status_code == 403


async def test_delete_provider(client: AsyncClient) -> None:
    admin = await login_token(client)
    await client.put(
        "/api/v1/providers/openai", json={"api_key": "sk-y"}, headers=bearer(admin)
    )
    resp = await client.delete("/api/v1/providers/openai", headers=bearer(admin))
    assert resp.status_code == 204
    resp = await client.get("/api/v1/providers", headers=bearer(admin))
    assert all(p["provider"] != "openai" for p in resp.json())


async def test_unknown_provider_404(client: AsyncClient) -> None:
    admin = await login_token(client)
    resp = await client.put(
        "/api/v1/providers/bogus", json={"api_key": "x"}, headers=bearer(admin)
    )
    assert resp.status_code == 404


async def test_models_catalog_available_flag(client: AsyncClient) -> None:
    admin = await login_token(client)
    # Sans clé : les modèles cloud sont indisponibles.
    resp = await client.get("/api/v1/models", headers=bearer(admin))
    assert resp.status_code == 200
    models = resp.json()
    anthropic_models = [m for m in models if m["provider"] == "anthropic"]
    assert anthropic_models and all(not m["available"] for m in anthropic_models)

    # Après enregistrement d'une clé : disponibles.
    await client.put(
        "/api/v1/providers/anthropic", json={"api_key": "sk-z"}, headers=bearer(admin)
    )
    resp = await client.get("/api/v1/models", headers=bearer(admin))
    anthropic_models = [m for m in resp.json() if m["provider"] == "anthropic"]
    assert all(m["available"] for m in anthropic_models)
