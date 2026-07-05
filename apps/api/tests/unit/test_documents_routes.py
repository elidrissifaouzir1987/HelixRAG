"""Visibilité de la Bibliothèque et de la file (T017, SC-007) + filtres.

Un membre hors d'une collection ne voit AUCUN de ses documents — ni dans
/documents (liste), ni dans le détail (404), ni dans /ingest/jobs. Filtres
doc_type et q vérifiés.
"""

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


# ── SC-007 : cloisonnement par collection ────────────────────────────────────


async def test_member_outside_collection_sees_nothing(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    admin_token = await login_token(client)
    collection_id = await _create_collection(client, admin_token, "Confidentiel")
    await _upload_and_drain(app, client, admin_token, collection_id, ["sample.pdf"])

    # Récupère l'id du document (vu par l'admin).
    admin_docs = await client.get("/api/v1/documents", headers=bearer(admin_token))
    assert admin_docs.json()["total"] == 1
    doc_id = admin_docs.json()["items"][0]["id"]

    # Un membre non affecté à la collection.
    await create_user_api(client, admin_token, email="dehors@test.dev")
    outsider = await login_token(client, email="dehors@test.dev")

    # Bibliothèque vide.
    docs = await client.get("/api/v1/documents", headers=bearer(outsider))
    assert docs.status_code == 200
    assert docs.json() == {"items": [], "total": 0}

    # Détail : 404 (ne révèle pas l'existence).
    detail = await client.get(f"/api/v1/documents/{doc_id}", headers=bearer(outsider))
    assert detail.status_code == 404
    assert detail.json()["error"]["code"] == "not_found"

    # Chunks : 404 également.
    chunks = await client.get(
        f"/api/v1/documents/{doc_id}/chunks", headers=bearer(outsider)
    )
    assert chunks.status_code == 404

    # File d'ingestion : vide pour l'outsider.
    jobs = await client.get("/api/v1/ingest/jobs", headers=bearer(outsider))
    assert jobs.status_code == 200 and jobs.json() == []


async def test_member_of_collection_sees_documents(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    admin_token = await login_token(client)
    collection_id = await _create_collection(client, admin_token, "Partagée")
    member = await create_user_api(client, admin_token, email="dedans@test.dev")
    member_token = await login_token(client, email="dedans@test.dev")
    # Affecte le membre à la collection.
    await client.put(
        f"/api/v1/collections/{collection_id}/members/{member['id']}",
        json={},
        headers=bearer(admin_token),
    )
    await _upload_and_drain(app, client, admin_token, collection_id, ["sample.pdf"])

    docs = await client.get("/api/v1/documents", headers=bearer(member_token))
    assert docs.json()["total"] == 1
    jobs = await client.get("/api/v1/ingest/jobs", headers=bearer(member_token))
    assert len(jobs.json()) == 1


# ── Filtres ──────────────────────────────────────────────────────────────────


async def test_filters_doc_type_and_query(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    admin_token = await login_token(client)
    collection_id = await _create_collection(client, admin_token, "Mixte")
    await _upload_and_drain(
        app, client, admin_token, collection_id, ["sample.pdf", "sample.md"]
    )

    # Filtre doc_type=pdf → un seul document.
    pdf_only = await client.get(
        "/api/v1/documents?doc_type=pdf", headers=bearer(admin_token)
    )
    assert pdf_only.json()["total"] == 1
    assert pdf_only.json()["items"][0]["doc_type"] == "pdf"

    # Filtre doc_type=text → l'autre.
    text_only = await client.get(
        "/api/v1/documents?doc_type=text", headers=bearer(admin_token)
    )
    assert text_only.json()["total"] == 1
    assert text_only.json()["items"][0]["doc_type"] == "text"

    # Filtre q sur le titre (icontains).
    q = await client.get(
        "/api/v1/documents?q=rapport", headers=bearer(admin_token)
    )
    assert q.json()["total"] == 1
    assert q.json()["items"][0]["title"] == "Rapport trimestriel"

    # Filtre collection_id.
    by_collection = await client.get(
        f"/api/v1/documents?collection_id={collection_id}", headers=bearer(admin_token)
    )
    assert by_collection.json()["total"] == 2
