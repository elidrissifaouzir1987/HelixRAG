"""Pipeline d'ingestion bout-en-bout via l'API (T015/T016, US1).

Login admin → collection → FakeMLClient injecté → POST /uploads → attente de la
file → vérifications Bibliothèque (done, chunks embedés, ancrage) + échec propre
d'un fichier corrompu (SC-008) + retry + dédup exacte (FR-008/SC-005).
"""

from pathlib import Path

import pytest
from conftest import bearer, login_token
from fastapi import FastAPI
from httpx import AsyncClient

from helixrag_core.ml.client import FakeMLClient

FIXTURES = Path(__file__).parent.parent / "fixtures"


async def _create_collection(client: AsyncClient, token: str, name: str = "Docs") -> str:
    resp = await client.post(
        "/api/v1/collections", json={"name": name}, headers=bearer(token)
    )
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


def _file(name: str) -> tuple[str, bytes, str]:
    return (name, (FIXTURES / name).read_bytes(), "application/octet-stream")


async def _upload(
    client: AsyncClient, token: str, collection_id: str, names: list[str]
) -> list[dict]:
    files = [("files", _file(n)) for n in names]
    resp = await client.post(
        "/api/v1/uploads",
        data={"collection_id": collection_id},
        files=files,
        headers=bearer(token),
    )
    assert resp.status_code == 202, resp.text
    return list(resp.json()["jobs"])


async def _drain(app: FastAPI) -> None:
    await app.state.job_queue.join()


# ── Bout-en-bout heureux ─────────────────────────────────────────────────────


async def test_upload_ingests_md_and_pdf_end_to_end(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    token = await login_token(client)
    collection_id = await _create_collection(client, token)

    jobs = await _upload(client, token, collection_id, ["sample.md", "sample.pdf"])
    assert len(jobs) == 2
    assert all(j["status"] == "pending" for j in jobs)

    await _drain(app)

    # File : tout est terminé.
    listed = await client.get("/api/v1/ingest/jobs", headers=bearer(token))
    assert listed.status_code == 200
    statuses = {j["filename"]: j["status"] for j in listed.json()}
    assert statuses == {"sample.md": "done", "sample.pdf": "done"}

    # Bibliothèque : 2 documents visibles.
    docs = await client.get("/api/v1/documents", headers=bearer(token))
    assert docs.status_code == 200
    body = docs.json()
    assert body["total"] == 2
    titles = {d["title"] for d in body["items"]}
    assert "Rapport trimestriel" in titles  # titre issu de l'IR (metadata.title)
    assert "Guide d'ingestion" in titles  # titre issu du 1er heading markdown

    # Le PDF a des chunks ancrés, dont un tableau non coupé.
    pdf_doc = next(d for d in body["items"] if d["title"] == "Rapport trimestriel")
    assert pdf_doc["doc_type"] == "pdf"
    assert pdf_doc["current_version_no"] == 1
    chunks = await client.get(
        f"/api/v1/documents/{pdf_doc['id']}/chunks", headers=bearer(token)
    )
    assert chunks.status_code == 200
    chunk_items = chunks.json()["items"]
    assert chunk_items, "aucun chunk"
    kinds = {c["kind"] for c in chunk_items}
    assert "table" in kinds
    table_chunk = next(c for c in chunk_items if c["kind"] == "table")
    assert "Trimestre" in table_chunk["text"]
    assert table_chunk["page"] == 1
    # Ancrage : chaque chunk connaît sa section.
    assert all("section_path" in c for c in chunk_items)
    # Les textes ont bien été embedés (FakeML a enregistré les appels).
    assert fake_ml.embedded_texts


async def test_document_detail_exposes_locations_and_versions(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    token = await login_token(client)
    collection_id = await _create_collection(client, token)
    await _upload(client, token, collection_id, ["sample.docx"])
    await _drain(app)

    docs = await client.get("/api/v1/documents", headers=bearer(token))
    doc_id = docs.json()["items"][0]["id"]

    detail = await client.get(f"/api/v1/documents/{doc_id}", headers=bearer(token))
    assert detail.status_code == 200
    data = detail.json()
    assert data["locations"], "aucune localisation"
    assert data["locations"][0]["connector_slug"] == "upload"
    assert data["locations"][0]["path"] == "sample.docx"
    assert data["versions"][0]["version_no"] == 1
    assert data["versions"][0]["is_current"] is True


# ── Échec propre (SC-008) + retry ────────────────────────────────────────────


async def test_corrupted_file_fails_others_succeed(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    token = await login_token(client)
    collection_id = await _create_collection(client, token)
    # corrupted.pdf n'a PAS de fixture .ir.json → FakeML lève MLClientError.
    await _upload(client, token, collection_id, ["sample.md", "corrupted.pdf"])
    await _drain(app)

    listed = await client.get("/api/v1/ingest/jobs", headers=bearer(token))
    by_name = {j["filename"]: j for j in listed.json()}
    assert by_name["sample.md"]["status"] == "done"
    corrupted = by_name["corrupted.pdf"]
    assert corrupted["status"] == "failed"
    assert corrupted["error"]  # cause lisible présente
    assert len(corrupted["error"]) <= 2000

    # Retry sur un job failed : accepté, attempts+1, repasse en file.
    retry = await client.post(
        f"/api/v1/ingest/jobs/{corrupted['id']}/retry", headers=bearer(token)
    )
    assert retry.status_code == 202
    assert retry.json()["status"] == "pending"
    await _drain(app)
    # Toujours failed après retry (le fichier reste corrompu), mais sans exception.
    again = await client.get("/api/v1/ingest/jobs", headers=bearer(token))
    corrupted2 = next(j for j in again.json() if j["filename"] == "corrupted.pdf")
    assert corrupted2["status"] == "failed"


async def test_retry_rejected_on_non_failed_job(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    token = await login_token(client)
    collection_id = await _create_collection(client, token)
    await _upload(client, token, collection_id, ["sample.md"])
    await _drain(app)
    done_job = (await client.get("/api/v1/ingest/jobs", headers=bearer(token))).json()[0]
    assert done_job["status"] == "done"

    retry = await client.post(
        f"/api/v1/ingest/jobs/{done_job['id']}/retry", headers=bearer(token)
    )
    assert retry.status_code == 409
    assert retry.json()["error"]["code"] == "job_not_retryable"


# ── Dédup exacte (FR-008 / SC-005) ───────────────────────────────────────────


async def test_reupload_same_file_no_duplicate(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    token = await login_token(client)
    collection_id = await _create_collection(client, token)

    await _upload(client, token, collection_id, ["sample.pdf"])
    await _drain(app)
    first = await client.get("/api/v1/documents", headers=bearer(token))
    assert first.json()["total"] == 1
    doc_id = first.json()["items"][0]["id"]

    # Ré-upload du MÊME fichier : aucun nouveau document, même identité.
    await _upload(client, token, collection_id, ["sample.pdf"])
    await _drain(app)
    second = await client.get("/api/v1/documents", headers=bearer(token))
    assert second.json()["total"] == 1
    assert second.json()["items"][0]["id"] == doc_id
    # Toujours une seule version (dédup exacte → pas de nouvelle version).
    assert second.json()["items"][0]["current_version_no"] == 1


# ── Garde-fous d'entrée (415) ────────────────────────────────────────────────


async def test_unsupported_extension_rejected(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    token = await login_token(client)
    collection_id = await _create_collection(client, token)
    files = [("files", ("archive.zip", b"PK\x03\x04zip", "application/zip"))]
    resp = await client.post(
        "/api/v1/uploads",
        data={"collection_id": collection_id},
        files=files,
        headers=bearer(token),
    )
    assert resp.status_code == 415
    assert resp.json()["error"]["code"] == "unsupported_format"


@pytest.mark.parametrize("max_mb", [1])
async def test_file_too_large_rejected(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient, max_mb: int
) -> None:
    app.state.settings.max_upload_mb = max_mb
    token = await login_token(client)
    collection_id = await _create_collection(client, token)
    big = b"x" * (max_mb * 1024 * 1024 + 1)
    files = [("files", ("big.txt", big, "text/plain"))]
    resp = await client.post(
        "/api/v1/uploads",
        data={"collection_id": collection_id},
        files=files,
        headers=bearer(token),
    )
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "file_too_large"
