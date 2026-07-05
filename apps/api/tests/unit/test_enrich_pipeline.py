"""Enrichissement optionnel intégré au pipeline (T033, FR-007).

Via l'API (chemin fiable, une connexion par requête) :
- LLM configuré (FakeLLM patché) → les chunks textuels portent un `summary`.
- LLM NON configuré (défaut) → ingestion complète et inchangée (FR-007) : rien
  n'échoue, aucun summary.
"""

from pathlib import Path

import pytest
from conftest import bearer, login_token
from fastapi import FastAPI
from httpx import AsyncClient

from helixrag_core.llm.provider import FakeLLMProvider
from helixrag_core.ml.client import FakeMLClient

FIXTURES = Path(__file__).parent.parent / "fixtures"


async def _collection(client: AsyncClient, token: str) -> str:
    resp = await client.post(
        "/api/v1/collections", json={"name": "Docs"}, headers=bearer(token)
    )
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


async def _upload(client: AsyncClient, token: str, collection_id: str, name: str) -> None:
    data = (FIXTURES / name).read_bytes()
    resp = await client.post(
        "/api/v1/uploads",
        data={"collection_id": collection_id},
        files=[("files", (name, data, "application/octet-stream"))],
        headers=bearer(token),
    )
    assert resp.status_code == 202, resp.text


async def _chunks(client: AsyncClient, token: str, doc_id: str) -> list[dict]:
    resp = await client.get(
        f"/api/v1/documents/{doc_id}/chunks", headers=bearer(token)
    )
    assert resp.status_code == 200
    return list(resp.json()["items"])


async def test_enrichment_adds_summaries_when_llm_configured(
    app: FastAPI,
    client: AsyncClient,
    fake_ml: FakeMLClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Patche la fabrique de provider : renvoie un FakeLLM déterministe.
    monkeypatch.setattr(
        "helixrag_core.llm.provider.build_enrichment_provider",
        lambda settings: FakeLLMProvider(),
    )
    token = await login_token(client)
    collection_id = await _collection(client, token)
    await _upload(client, token, collection_id, "sample.pdf")
    await app.state.job_queue.join()

    docs = await client.get("/api/v1/documents", headers=bearer(token))
    doc_id = docs.json()["items"][0]["id"]
    chunks = await _chunks(client, token, doc_id)

    # Les chunks textuels substantiels (> 200 car.) portent un résumé.
    text_chunks = [c for c in chunks if c["kind"] == "text"]
    assert text_chunks, "aucun chunk texte"
    assert any(c["summary"] for c in text_chunks), "aucun summary produit"


async def test_ingestion_unchanged_without_llm(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    # Aucun enrichment_llm configuré (défaut None) → aucun enrichissement, aucun échec.
    token = await login_token(client)
    collection_id = await _collection(client, token)
    await _upload(client, token, collection_id, "sample.pdf")
    await app.state.job_queue.join()

    jobs = await client.get("/api/v1/ingest/jobs", headers=bearer(token))
    assert all(j["status"] == "done" for j in jobs.json())

    docs = await client.get("/api/v1/documents", headers=bearer(token))
    doc_id = docs.json()["items"][0]["id"]
    chunks = await _chunks(client, token, doc_id)
    assert chunks, "aucun chunk"
    assert all(c["summary"] is None for c in chunks)
