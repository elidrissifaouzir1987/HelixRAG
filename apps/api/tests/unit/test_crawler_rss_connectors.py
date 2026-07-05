"""Crawler & RSS bout-en-bout sur serveur HTTP local éphémère (US2, T009-T011).

Aucun réseau externe : un ``http.server`` tourne dans un thread sur un port libre
et sert des fixtures (site 3 pages interliées + 1 page bloquée par robots.txt + un
flux RSS). On passe par le vrai ``run_sync`` via l'API (pattern folder), avec
fake_ml, et on vérifie SC-004 (3 pages, page interdite absente, idempotence,
modification → 1 retraité) et SC-005 (RSS N puis +1).
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from conftest import bearer, login_token
from fastapi import FastAPI
from httpx import AsyncClient

from helixrag_core.ml.client import FakeMLClient

pytestmark = pytest.mark.usefixtures("fake_ml")


# ── Serveur de fixtures ───────────────────────────────────────────────────────


class _FixtureState:
    """Contenu servi, mutable pour simuler une modification entre deux syncs."""

    def __init__(self) -> None:
        self.pages: dict[str, str] = {
            "/": (
                "<html><head><title>Accueil</title></head><body>"
                "<h1>Accueil</h1><p>Bienvenue sur le site de test avec assez de "
                "texte pour que l'extraction produise un contenu principal exploitable "
                "et significatif.</p>"
                "<a href='/page-a'>Page A</a> <a href='/page-b'>Page B</a> "
                "<a href='/secret'>Secret</a></body></html>"
            ),
            "/page-a": (
                "<html><head><title>Page A</title></head><body>"
                "<h1>Page A</h1><p>Contenu détaillé de la page A, suffisamment long "
                "pour être extrait proprement par le lecteur d'article et former un "
                "vrai document.</p><a href='/'>Retour</a></body></html>"
            ),
            "/page-b": (
                "<html><head><title>Page B</title></head><body>"
                "<h1>Page B</h1><p>La page B parle d'autre chose encore, avec un "
                "paragraphe consistant pour l'extraction de contenu principal.</p>"
                "</body></html>"
            ),
            "/secret": (
                "<html><head><title>Secret</title></head><body>"
                "<h1>Interdit</h1><p>Cette page est bloquée par robots.txt et ne doit "
                "jamais être ingérée par le crawler respectueux.</p></body></html>"
            ),
        }
        self.robots = "User-agent: *\nDisallow: /secret\n"
        self.rss_items = [
            ("urn:post:1", "Premier billet", "Contenu du premier billet de test."),
            ("urn:post:2", "Deuxième billet", "Contenu du deuxième billet de test."),
        ]

    def rss_xml(self) -> str:
        entries = "".join(
            f"<item><guid>{gid}</guid><title>{title}</title>"
            f"<description>{desc}</description>"
            f"<link>http://feed.local/{gid}</link></item>"
            for gid, title, desc in self.rss_items
        )
        return (
            "<?xml version='1.0'?><rss version='2.0'><channel>"
            "<title>Flux test</title><link>http://feed.local</link>"
            f"{entries}</channel></rss>"
        )


def _make_handler(state: _FixtureState) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args: object) -> None:  # silence
            pass

        def do_GET(self) -> None:
            path = self.path.split("?")[0].split("#")[0]
            if path == "/robots.txt":
                self._send(200, state.robots, "text/plain")
            elif path == "/feed.xml":
                self._send(200, state.rss_xml(), "application/rss+xml")
            elif path in state.pages:
                self._send(200, state.pages[path], "text/html; charset=utf-8")
            else:
                self._send(404, "not found", "text/plain")

        def _send(self, code: int, body: str, content_type: str) -> None:
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


@pytest.fixture
def http_fixture() -> Iterator[tuple[str, _FixtureState]]:
    state = _FixtureState()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _make_handler(state))
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}", state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


# ── Helpers API ───────────────────────────────────────────────────────────────


async def _collection(client: AsyncClient, token: str) -> str:
    resp = await client.post(
        "/api/v1/collections", json={"name": "Web"}, headers=bearer(token)
    )
    return str(resp.json()["id"])


async def _source(
    client: AsyncClient, token: str, collection_id: str, slug: str, config: dict
) -> str:
    resp = await client.post(
        "/api/v1/sources",
        json={
            "connector_slug": slug,
            "name": f"src-{slug}",
            "collection_id": collection_id,
            "config": config,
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


# ── Crawler (SC-004) ──────────────────────────────────────────────────────────


async def test_crawler_respects_robots_and_is_idempotent(
    app: FastAPI, client: AsyncClient, http_fixture: tuple[str, _FixtureState],
    fake_ml: FakeMLClient,
) -> None:
    base_url, state = http_fixture
    token = await login_token(client)
    collection_id = await _collection(client, token)
    source_id = await _source(
        client, token, collection_id, "crawler",
        {"start_urls": [base_url + "/"], "max_depth": 2},
    )

    # ── Sync 1 : 3 pages (accueil, A, B) ; /secret bloquée par robots.txt ──
    run1 = await _sync(app, client, token, source_id)
    assert run1["status"] == "success", run1
    assert run1["stats"]["ingested"] == 3

    docs = await client.get("/api/v1/documents", headers=bearer(token))
    titles = {d["title"] for d in docs.json()["items"]}
    assert "Interdit" not in titles  # /secret jamais ingérée
    assert {"Accueil", "Page A", "Page B"} <= titles

    # ── Sync 2 : rien changé → 0 retraité (idempotence) ──
    run2 = await _sync(app, client, token, source_id)
    assert run2["stats"]["ingested"] == 0
    assert run2["stats"]["removed"] == 0

    # ── Modification de page-b → 1 seul retraité ──
    state.pages["/page-b"] = (
        "<html><head><title>Page B</title></head><body><h1>Page B</h1>"
        "<p>Le contenu de la page B a été entièrement révisé avec un nouveau "
        "paragraphe long et différent pour changer le hash du texte extrait.</p>"
        "</body></html>"
    )
    run3 = await _sync(app, client, token, source_id)
    assert run3["stats"]["ingested"] == 1, run3


async def test_crawler_unreachable_start_errors(
    app: FastAPI, client: AsyncClient, fake_ml: FakeMLClient
) -> None:
    token = await login_token(client)
    collection_id = await _collection(client, token)
    # Port fermé → site de départ injoignable.
    source_id = await _source(
        client, token, collection_id, "crawler",
        {"start_urls": ["http://127.0.0.1:9/"], "max_depth": 1},
    )
    run = await _sync(app, client, token, source_id)
    assert run["status"] == "error"
    assert run["error"]


# ── RSS (SC-005) ──────────────────────────────────────────────────────────────


async def test_rss_ingests_entries_then_delta(
    app: FastAPI, client: AsyncClient, http_fixture: tuple[str, _FixtureState],
    fake_ml: FakeMLClient,
) -> None:
    base_url, state = http_fixture
    token = await login_token(client)
    collection_id = await _collection(client, token)
    source_id = await _source(
        client, token, collection_id, "rss", {"feed_url": base_url + "/feed.xml"}
    )

    # ── Sync 1 : N=2 entrées → 2 documents ──
    run1 = await _sync(app, client, token, source_id)
    assert run1["status"] == "success", run1
    assert run1["stats"]["ingested"] == 2

    # ── Sync 2 : rien de neuf → 0 ──
    run2 = await _sync(app, client, token, source_id)
    assert run2["stats"]["ingested"] == 0

    # ── +1 entrée → +1 document ──
    state.rss_items.insert(
        0, ("urn:post:3", "Troisième billet", "Un tout nouveau billet paru.")
    )
    run3 = await _sync(app, client, token, source_id)
    assert run3["stats"]["ingested"] == 1, run3

    docs = await client.get("/api/v1/documents", headers=bearer(token))
    titles = {d["title"] for d in docs.json()["items"]}
    assert {"Premier billet", "Deuxième billet", "Troisième billet"} <= titles
