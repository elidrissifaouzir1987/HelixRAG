"""Routes du graphe (T006, contracts/api.md) — RBAC et permissions bout en bout.

Flux : upload (FakeML) → POST /graph/extract (admin, heuristique) → drain →
/graph peuplé. Vérifie : extraction admin-only (403 member), contradictions 409
llm_required sans modèle, cloisonnement (member hors collection = graphe vide).
"""

from __future__ import annotations

from pathlib import Path

from conftest import bearer, create_user_api, login_token
from fastapi import FastAPI
from httpx import AsyncClient

from helixrag_core.ml.client import FakeMLClient

FIXTURES = Path(__file__).parent.parent / "fixtures"


async def _create_collection(client: AsyncClient, token: str, name: str) -> str:
    resp = await client.post(
        "/api/v1/collections", json={"name": name}, headers=bearer(token)
    )
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


async def _upload_and_drain(
    app: FastAPI, client: AsyncClient, token: str, collection_id: str, names: list[str]
) -> None:
    files = [
        ("files", (n, (FIXTURES / n).read_bytes(), "application/octet-stream"))
        for n in names
    ]
    resp = await client.post(
        "/api/v1/uploads",
        data={"collection_id": collection_id},
        files=files,
        headers=bearer(token),
    )
    assert resp.status_code == 202, resp.text
    await app.state.job_queue.join()


async def _extract_and_drain(
    app: FastAPI, client: AsyncClient, token: str, collection_id: str | None = None
) -> None:
    body = {"collection_id": collection_id} if collection_id else {}
    resp = await client.post(
        "/api/v1/graph/extract", json=body, headers=bearer(token)
    )
    assert resp.status_code == 202, resp.text
    await app.state.job_queue.join()


# ── Extraction admin-only + graphe peuplé ────────────────────────────────────


async def test_extract_then_graph_populated(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    admin_token = await login_token(client)
    collection_id = await _create_collection(client, admin_token, "Corpus")
    await _upload_and_drain(app, client, admin_token, collection_id, ["sample.md"])
    await _extract_and_drain(app, client, admin_token, collection_id)

    graph = await client.get("/api/v1/graph", headers=bearer(admin_token))
    assert graph.status_code == 200
    body = graph.json()
    assert body["total_nodes"] >= 1
    assert any(n["kind"] == "entity" for n in body["nodes"])
    assert "truncated" in body
    # Communautés : chaque nœud servi porte un numéro (Louvain sur le sous-graphe).
    assert all(isinstance(n["community"], int) for n in body["nodes"])


async def test_extract_forbidden_for_member(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    admin_token = await login_token(client)
    await create_user_api(client, admin_token, email="m@test.dev")
    member_token = await login_token(client, email="m@test.dev")

    resp = await client.post(
        "/api/v1/graph/extract", json={}, headers=bearer(member_token)
    )
    assert resp.status_code == 403


async def test_extract_conflict_when_in_progress(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    admin_token = await login_token(client)
    collection_id = await _create_collection(client, admin_token, "C")
    await _upload_and_drain(app, client, admin_token, collection_id, ["sample.md"])

    # Premier extract (sans drain) laisse un job pending/running.
    first = await client.post(
        "/api/v1/graph/extract",
        json={"collection_id": collection_id},
        headers=bearer(admin_token),
    )
    assert first.status_code == 202
    # Second immédiat sur le même périmètre → 409.
    second = await client.post(
        "/api/v1/graph/extract",
        json={"collection_id": collection_id},
        headers=bearer(admin_token),
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "extraction_in_progress"
    await app.state.job_queue.join()


# ── Permissions : member hors collection ─────────────────────────────────────


async def test_member_outside_collection_sees_empty_graph(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    admin_token = await login_token(client)
    collection_id = await _create_collection(client, admin_token, "Privé")
    await _upload_and_drain(app, client, admin_token, collection_id, ["sample.md"])
    await _extract_and_drain(app, client, admin_token, collection_id)

    await create_user_api(client, admin_token, email="out@test.dev")
    outsider = await login_token(client, email="out@test.dev")

    graph = await client.get("/api/v1/graph", headers=bearer(outsider))
    assert graph.status_code == 200
    assert graph.json()["nodes"] == []
    assert graph.json()["total_nodes"] == 0


# ── Contradictions : 409 sans modèle ─────────────────────────────────────────


async def test_contradictions_requires_llm(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    admin_token = await login_token(client)
    collection_id = await _create_collection(client, admin_token, "C")
    await _upload_and_drain(app, client, admin_token, collection_id, ["sample.md"])

    docs = await client.get("/api/v1/documents", headers=bearer(admin_token))
    doc_id = docs.json()["items"][0]["id"]

    resp = await client.post(
        f"/api/v1/documents/{doc_id}/contradictions", headers=bearer(admin_token)
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "llm_required"


async def test_related_and_entity_404_when_unauthorized(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    admin_token = await login_token(client)
    collection_id = await _create_collection(client, admin_token, "Privé")
    await _upload_and_drain(app, client, admin_token, collection_id, ["sample.md"])

    docs = await client.get("/api/v1/documents", headers=bearer(admin_token))
    doc_id = docs.json()["items"][0]["id"]

    await create_user_api(client, admin_token, email="out@test.dev")
    outsider = await login_token(client, email="out@test.dev")

    # related sur un document non autorisé → 404.
    related = await client.get(
        f"/api/v1/documents/{doc_id}/related", headers=bearer(outsider)
    )
    assert related.status_code == 404

    # contradictions sur un document non autorisé → 404 (pas 409).
    contra = await client.post(
        f"/api/v1/documents/{doc_id}/contradictions", headers=bearer(outsider)
    )
    assert contra.status_code == 404
