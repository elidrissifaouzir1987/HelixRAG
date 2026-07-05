"""TDD routes admin (006, T002) — RBAC + conformité contrat /admin/*.

Vérifie : /admin/stats, /admin/quota GET/PUT, /admin/users/{id}/quota PUT réservés à
l'admin (non-admin → 403), formes de réponse conformes à contracts/api.md, et l'aller-
retour du quota global + surcharge utilisateur.
"""

from __future__ import annotations

from conftest import bearer, create_user_api, login_token
from httpx import AsyncClient

STATS = "/api/v1/admin/stats"
QUOTA = "/api/v1/admin/quota"


async def test_stats_requires_admin(client: AsyncClient) -> None:
    admin_token = await login_token(client)
    member = await create_user_api(client, admin_token, email="m@test.dev")
    member_token = await login_token(client, email="m@test.dev")

    for url in (STATS, QUOTA):
        resp = await client.get(url, headers=bearer(member_token))
        assert resp.status_code == 403, url
        assert resp.json()["error"]["code"] == "forbidden"

    resp = await client.put(QUOTA, json={"default_monthly_usd": 1.0}, headers=bearer(member_token))
    assert resp.status_code == 403
    resp = await client.put(
        f"/api/v1/admin/users/{member['id']}/quota",
        json={"monthly_usd": 1.0}, headers=bearer(member_token),
    )
    assert resp.status_code == 403


async def test_stats_shape_on_empty_base(client: AsyncClient) -> None:
    admin_token = await login_token(client)
    resp = await client.get(STATS, headers=bearer(admin_token))
    assert resp.status_code == 200
    body = resp.json()
    # Toutes les sections du contrat sont présentes.
    assert set(body) == {"volumes", "costs", "quality", "health", "users"}
    assert set(body["volumes"]) == {
        "documents", "chunks", "entities", "conversations", "users"
    }
    assert set(body["costs"]) == {"month_usd", "total_usd", "by_provider", "by_model"}
    assert set(body["quality"]) == {
        "no_source_rate_30d", "top_documents", "recent_questions"
    }
    assert set(body["health"]) == {
        "api", "ml", "ollama", "pending_jobs", "sources_in_error"
    }
    # Base vierge → l'admin lui-même est le seul utilisateur, coûts à zéro.
    assert body["costs"]["month_usd"] == 0.0
    assert body["volumes"]["users"] == 1
    assert body["health"]["api"] is True
    admin_row = body["users"][0]
    assert set(admin_row) == {"id", "email", "month_cost_usd", "quota_usd"}
    assert admin_row["quota_usd"] is None


async def test_global_quota_round_trip(client: AsyncClient) -> None:
    admin_token = await login_token(client)
    # Défaut : None (illimité).
    resp = await client.get(QUOTA, headers=bearer(admin_token))
    assert resp.status_code == 200
    assert resp.json() == {"default_monthly_usd": None}

    # Fixe puis relit.
    resp = await client.put(
        QUOTA, json={"default_monthly_usd": 12.5}, headers=bearer(admin_token)
    )
    assert resp.status_code == 204
    resp = await client.get(QUOTA, headers=bearer(admin_token))
    assert resp.json() == {"default_monthly_usd": 12.5}

    # Remise à illimité (null).
    resp = await client.put(
        QUOTA, json={"default_monthly_usd": None}, headers=bearer(admin_token)
    )
    assert resp.status_code == 204
    resp = await client.get(QUOTA, headers=bearer(admin_token))
    assert resp.json() == {"default_monthly_usd": None}


async def test_user_quota_override_reflected_in_stats(client: AsyncClient) -> None:
    admin_token = await login_token(client)
    member = await create_user_api(client, admin_token, email="q@test.dev")

    resp = await client.put(
        f"/api/v1/admin/users/{member['id']}/quota",
        json={"monthly_usd": 3.0}, headers=bearer(admin_token),
    )
    assert resp.status_code == 204

    resp = await client.get(STATS, headers=bearer(admin_token))
    users = {u["email"]: u for u in resp.json()["users"]}
    assert users["q@test.dev"]["quota_usd"] == 3.0

    # null = hérite du global.
    resp = await client.put(
        f"/api/v1/admin/users/{member['id']}/quota",
        json={"monthly_usd": None}, headers=bearer(admin_token),
    )
    assert resp.status_code == 204
    resp = await client.get(STATS, headers=bearer(admin_token))
    users = {u["email"]: u for u in resp.json()["users"]}
    assert users["q@test.dev"]["quota_usd"] is None


async def test_user_quota_unknown_user_404(client: AsyncClient) -> None:
    import uuid

    admin_token = await login_token(client)
    resp = await client.put(
        f"/api/v1/admin/users/{uuid.uuid4()}/quota",
        json={"monthly_usd": 1.0}, headers=bearer(admin_token),
    )
    assert resp.status_code == 404
