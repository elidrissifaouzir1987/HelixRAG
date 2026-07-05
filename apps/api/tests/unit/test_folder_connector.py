"""Connecteur « Dossier surveillé » bout-en-bout (US3, T026).

Sync incrémental via l'API + file : ajout, modification (→ nouvelle version),
suppression (→ document `removed` s'il n'a plus de localisation). Stats exactes
du SourceRun. Utilise des fichiers .md/.txt (extracteur pur Python + fake_ml).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import bearer, login_token
from fastapi import FastAPI
from httpx import AsyncClient

from helixrag_core.ml.client import FakeMLClient

pytestmark = pytest.mark.usefixtures("fake_ml")


async def _collection(client: AsyncClient, token: str) -> str:
    resp = await client.post(
        "/api/v1/collections", json={"name": "Docs"}, headers=bearer(token)
    )
    return str(resp.json()["id"])


async def _folder_source(
    client: AsyncClient, token: str, collection_id: str, path: Path
) -> str:
    resp = await client.post(
        "/api/v1/sources",
        json={
            "connector_slug": "folder",
            "name": "Dossier",
            "collection_id": collection_id,
            "config": {"path": str(path)},
        },
        headers=bearer(token),
    )
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


async def _sync(app: FastAPI, client: AsyncClient, token: str, source_id: str) -> dict:
    resp = await client.post(
        f"/api/v1/sources/{source_id}/sync", headers=bearer(token)
    )
    assert resp.status_code == 202, resp.text
    await app.state.job_queue.join()
    runs = await client.get(
        f"/api/v1/sources/{source_id}/runs", headers=bearer(token)
    )
    return dict(runs.json()[0])


async def test_folder_sync_add_modify_delete(
    app: FastAPI, client: AsyncClient, tmp_path: Path, fake_ml: FakeMLClient
) -> None:
    token = await login_token(client)
    collection_id = await _collection(client, token)
    folder = tmp_path / "watched"
    folder.mkdir()
    (folder / "a.md").write_text("# Alpha\n\nPremier document.", encoding="utf-8")
    (folder / "b.txt").write_text("Bravo contenu initial.", encoding="utf-8")

    source_id = await _folder_source(client, token, collection_id, folder)

    # ── Sync 1 : découverte de 2 fichiers ──
    run1 = await _sync(app, client, token, source_id)
    assert run1["status"] == "success"
    assert run1["stats"]["discovered"] == 2
    assert run1["stats"]["ingested"] == 2

    docs = await client.get("/api/v1/documents", headers=bearer(token))
    assert docs.json()["total"] == 2

    # ── Sync 2 : rien n'a changé → 0 découverte ──
    run2 = await _sync(app, client, token, source_id)
    assert run2["stats"]["discovered"] == 0
    assert run2["stats"]["ingested"] == 0

    # ── Modification de a.md → nouvelle version, suppression de b.txt → removed ──
    (folder / "a.md").write_text("# Alpha\n\nDocument révisé v2.", encoding="utf-8")
    (folder / "b.txt").unlink()

    run3 = await _sync(app, client, token, source_id)
    assert run3["stats"]["ingested"] == 1  # a.md re-version
    assert run3["stats"]["removed"] == 1  # b.txt supprimé

    # a.md a maintenant 2 versions, la v2 est courante.
    docs = await client.get(
        "/api/v1/documents?status=active", headers=bearer(token)
    )
    active_titles = {d["title"] for d in docs.json()["items"]}
    a_doc = next(d for d in docs.json()["items"] if d["title"] == "Alpha")
    assert a_doc["current_version_no"] == 2

    detail = await client.get(
        f"/api/v1/documents/{a_doc['id']}", headers=bearer(token)
    )
    versions = detail.json()["versions"]
    assert len(versions) == 2
    assert {v["version_no"] for v in versions} == {1, 2}

    # b.txt : document passé en removed (plus aucune localisation → invisible dans
    # la Bibliothèque, qui joint par localisation ; on vérifie l'état en base).
    assert "Bravo contenu initial." not in active_titles
    from sqlalchemy import select

    from helixrag_core.models import Document
    from helixrag_core.models.document import DocumentStatus

    async with app.state.session_factory() as session:
        removed = list(
            await session.scalars(
                select(Document).where(Document.status == DocumentStatus.REMOVED)
            )
        )
    assert len(removed) == 1
    assert removed[0].title == "b.txt"  # .txt sans titre → nom de fichier


async def test_folder_missing_path_errors_cleanly(
    app: FastAPI, client: AsyncClient, tmp_path: Path, fake_ml: FakeMLClient
) -> None:
    token = await login_token(client)
    collection_id = await _collection(client, token)
    # Crée la source pointant vers un dossier qui existe puis le supprime.
    real = tmp_path / "real"
    real.mkdir()
    source_id = await _folder_source(client, token, collection_id, real)
    real.rmdir()

    run = await _sync(app, client, token, source_id)
    assert run["status"] == "error"
    assert run["error"]

    # La source est marquée en erreur.
    listed = await client.get("/api/v1/sources", headers=bearer(token))
    src = next(s for s in listed.json() if s["id"] == source_id)
    assert src["status"] == "error"


async def test_double_sync_conflict(
    app: FastAPI, client: AsyncClient, tmp_path: Path, fake_ml: FakeMLClient
) -> None:
    """Un second sync alors qu'un run tourne encore → 409 sync_in_progress.

    On simule un run `running` en base pour rendre le verrou déterministe.
    """
    from sqlalchemy import select

    from helixrag_core.db import utcnow
    from helixrag_core.models import Source, SourceRun
    from helixrag_core.models.source import RunStatus

    token = await login_token(client)
    collection_id = await _collection(client, token)
    folder = tmp_path / "watched"
    folder.mkdir()
    source_id = await _folder_source(client, token, collection_id, folder)

    async with app.state.session_factory() as session:
        source = await session.scalar(select(Source).limit(1))
        assert source is not None
        session.add(
            SourceRun(
                source_id=source.id,
                started_at=utcnow(),
                status=RunStatus.RUNNING,
                stats={},
            )
        )
        await session.commit()

    resp = await client.post(
        f"/api/v1/sources/{source_id}/sync", headers=bearer(token)
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "sync_in_progress"
