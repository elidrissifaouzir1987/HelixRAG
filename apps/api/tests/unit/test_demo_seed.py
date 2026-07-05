"""TDD jeu de démo (006, T005) — POST /demo/seed : 202, jobs, idempotence, RBAC.

Sous `fake_ml`, les familles PUR PYTHON (texte md/txt + code py/ts) s'ingèrent
entièrement ; les binaires (bureautique/image/audio) n'ont pas de fixture IR et
échouent proprement (jamais d'exception). L'idempotence est vérifiée sur les contenus
réellement ingérés : re-seed → les documents déjà présents (dédup par hash) ne sont
plus enfilés.
"""

from __future__ import annotations

import asyncio

from conftest import bearer, create_user_api, login_token
from fastapi import FastAPI
from httpx import AsyncClient

from helixrag_core.demo import COLLECTION_NAME, generate_demo_files
from helixrag_core.ml.client import FakeMLClient

SEED = "/api/v1/demo/seed"

# Familles pur-Python : ces fichiers s'ingèrent complètement sous FakeMLClient.
_TEXT_CODE_EXTS = (".md", ".txt", ".py", ".ts")


def _text_code_count() -> int:
    return sum(
        1 for f in generate_demo_files() if f.filename.endswith(_TEXT_CODE_EXTS)
    )


def test_demo_corpus_bounds() -> None:
    """FR-004 : le corpus généré respecte ses bornes (≥ 12 fichiers / ≥ 5 familles)."""
    files = generate_demo_files()
    assert len(files) >= 12
    families = {
        "texte": (".md", ".txt"),
        "code": (".py", ".ts"),
        "bureautique": (".pdf", ".docx", ".pptx", ".xlsx"),
        "image": (".png",),
        "audio": (".wav",),
    }
    present = {
        name
        for name, exts in families.items()
        if any(f.filename.endswith(exts) for f in files)
    }
    assert len(present) >= 5, present


async def test_seed_requires_admin(client: AsyncClient) -> None:
    admin_token = await login_token(client)
    await create_user_api(client, admin_token, email="seedm@test.dev")
    member_token = await login_token(client, email="seedm@test.dev")
    resp = await client.post(SEED, headers=bearer(member_token))
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "forbidden"


async def test_seed_creates_collection_and_jobs(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    admin_token = await login_token(client)

    resp = await client.post(SEED, headers=bearer(admin_token))
    assert resp.status_code == 202, resp.text
    jobs = resp.json()["jobs"]
    # Tous les fichiers du corpus sont enfilés au premier passage.
    assert len(jobs) == len(generate_demo_files())
    await asyncio.wait_for(app.state.job_queue.join(), timeout=30)

    # La collection « Démo Omniscia » a été créée.
    resp = await client.get("/api/v1/collections", headers=bearer(admin_token))
    names = {c["name"] for c in resp.json()}
    assert COLLECTION_NAME in names

    # Les documents texte/code se sont ingérés (au moins autant que la famille pure).
    resp = await client.get("/api/v1/documents", headers=bearer(admin_token))
    total = resp.json()["total"]
    assert total >= _text_code_count()

    # Le corpus démo est cohérent avec l'éval : le Guide Ollama y figure.
    titles = {d["title"] for d in resp.json()["items"]}
    assert "Guide Ollama" in titles


async def test_seed_is_idempotent(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    admin_token = await login_token(client)

    first = await client.post(SEED, headers=bearer(admin_token))
    assert first.status_code == 202
    await asyncio.wait_for(app.state.job_queue.join(), timeout=30)
    docs_after_first = (
        await client.get("/api/v1/documents", headers=bearer(admin_token))
    ).json()["total"]

    # Re-seed : les contenus déjà ingérés (dédup par hash) ne sont plus enfilés.
    second = await client.post(SEED, headers=bearer(admin_token))
    assert second.status_code == 202
    reseeded = {j["filename"] for j in second.json()["jobs"]}
    # Aucun fichier texte/code (déjà ingéré) n'est ré-enfilé.
    assert not any(name.endswith(_TEXT_CODE_EXTS) for name in reseeded)
    await asyncio.wait_for(app.state.job_queue.join(), timeout=30)

    # Le nombre de documents n'a pas augmenté sur les contenus déjà présents.
    docs_after_second = (
        await client.get("/api/v1/documents", headers=bearer(admin_token))
    ).json()["total"]
    assert docs_after_second == docs_after_first
