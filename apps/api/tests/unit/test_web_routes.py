"""Routes web (005, T006) : PATCH web_enabled, POST force_web + 409 web_unavailable.

Le fournisseur web est injecté via `app.state.web_provider_override`
(FakeWebSearchProvider) et le fetch de page est neutralisé (monkeypatch) — aucun
réseau. On vérifie l'interrupteur par conversation, la sémantique force_web
(activation ponctuelle), et le 409 quand aucun provider n'est configuré.
"""

from __future__ import annotations

import json

import pytest
from chat_seed import add_member, make_collection, make_user, seed_document
from conftest import bearer, login_token
from fastapi import FastAPI
from httpx import AsyncClient

import helixrag_core.chat.web_fusion as web_fusion
from helixrag_core.llm.chat import FakeChatProvider
from helixrag_core.websearch.fetch import FetchedPage
from helixrag_core.websearch.provider import FakeWebSearchProvider, WebResult

pytestmark = pytest.mark.asyncio


async def _seed(app: FastAPI, email: str) -> None:
    async with app.state.session_factory() as session:
        member = await make_user(session, email)
        collection = await make_collection(session, "Support")
        await add_member(session, collection, member)
        await seed_document(
            session, collection, title="FAQ",
            chunks=["le ciel est bleu et la mer est calme"],  # hors sujet → faible conf.
        )
        await session.commit()
    app.state.chat_provider_override = FakeChatProvider(script=["Réponse. Voir [1]."])


def _install_web(app: FastAPI, monkeypatch: pytest.MonkeyPatch, *, fail: bool = False) -> None:
    app.state.web_provider_override = FakeWebSearchProvider(
        results=[WebResult(url="https://w.test/1", title="W", snippet="s", site="w.test")],
        fail=fail,
    )

    async def fake_fetch(url: str, *, timeout_s: float, max_chars: int) -> FetchedPage:
        return FetchedPage(url=url, title="W", text="Contenu web.", site="w.test")

    monkeypatch.setattr(web_fusion, "fetch_page", fake_fetch)


async def _consume_sse(
    client: AsyncClient, url: str, body: dict, token: str
) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    async with client.stream("POST", url, json=body, headers=bearer(token)) as response:
        assert response.status_code == 200, await response.aread()
        event_name = None
        async for line in response.aiter_lines():
            if line.startswith("event:"):
                event_name = line[len("event:"):].strip()
            elif line.startswith("data:") and event_name is not None:
                events.append((event_name, json.loads(line[len("data:"):].strip())))
                event_name = None
    return events


async def test_patch_web_enabled(client: AsyncClient, app: FastAPI) -> None:
    await _seed(app, "web-patch@test.dev")
    token = await login_token(client, "web-patch@test.dev")
    resp = await client.post(
        "/api/v1/conversations", json={"model_id": "qwen2.5:7b"}, headers=bearer(token)
    )
    conv_id = resp.json()["id"]
    assert resp.json()["web_enabled"] is False

    resp = await client.patch(
        f"/api/v1/conversations/{conv_id}",
        json={"web_enabled": True},
        headers=bearer(token),
    )
    assert resp.status_code == 200
    assert resp.json()["web_enabled"] is True


async def test_force_web_409_without_provider(client: AsyncClient, app: FastAPI) -> None:
    await _seed(app, "web-409@test.dev")
    # Aucun web_provider_override installé → 409 web_unavailable.
    token = await login_token(client, "web-409@test.dev")
    resp = await client.post(
        "/api/v1/conversations", json={"model_id": "qwen2.5:7b"}, headers=bearer(token)
    )
    conv_id = resp.json()["id"]
    resp = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"content": "actualité", "force_web": True},
        headers=bearer(token),
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "web_unavailable"


@pytest.mark.usefixtures("fake_ml")  # le stream embarque le retrieval → embed
async def test_force_web_extends_answer(
    client: AsyncClient, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _seed(app, "web-force@test.dev")
    _install_web(app, monkeypatch)
    token = await login_token(client, "web-force@test.dev")
    resp = await client.post(
        "/api/v1/conversations", json={"model_id": "qwen2.5:7b"}, headers=bearer(token)
    )
    conv_id = resp.json()["id"]
    # web désactivé sur la conversation, mais force_web l'active ponctuellement.
    events = await _consume_sse(
        client, f"/api/v1/conversations/{conv_id}/messages",
        {"content": "actualité hors corpus", "force_web": True}, token,
    )
    names = [e[0] for e in events]
    assert "web_search" in names
    # Le panneau sources contient une citation d'origine web.
    citations_ev = [d for n, d in events if n == "citations"]
    passages = citations_ev[-1]["passages"] if citations_ev else []
    assert any(p["origin"] == "web" for p in passages), "citation web dans le panneau"

    # Relecture : la citation web est persistée avec son URL.
    resp = await client.get(
        f"/api/v1/conversations/{conv_id}/messages", headers=bearer(token)
    )
    messages = resp.json()
    assistant = next(m for m in messages if m["role"] == "assistant")
    web_cits = [c for c in assistant["citations"] if c["origin"] == "web"]
    assert web_cits and web_cits[0]["url"] == "https://w.test/1"
    assert web_cits[0]["chunk_id"] is None


@pytest.mark.usefixtures("fake_ml")  # le stream embarque le retrieval → embed
async def test_auto_bascule_when_web_enabled(
    client: AsyncClient, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _seed(app, "web-auto@test.dev")
    _install_web(app, monkeypatch)
    token = await login_token(client, "web-auto@test.dev")
    resp = await client.post(
        "/api/v1/conversations", json={"model_id": "qwen2.5:7b"}, headers=bearer(token)
    )
    conv_id = resp.json()["id"]
    await client.patch(
        f"/api/v1/conversations/{conv_id}",
        json={"web_enabled": True},
        headers=bearer(token),
    )
    # Corpus hors sujet → faible confiance → bascule automatique (sans force_web).
    events = await _consume_sse(
        client, f"/api/v1/conversations/{conv_id}/messages",
        {"content": "quelle est l'actualité récente"}, token,
    )
    assert "web_search" in [e[0] for e in events]


@pytest.mark.usefixtures("fake_ml")  # le stream embarque le retrieval → embed
async def test_provider_failure_does_not_break_route(
    client: AsyncClient, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _seed(app, "web-routefail@test.dev")
    _install_web(app, monkeypatch, fail=True)
    token = await login_token(client, "web-routefail@test.dev")
    resp = await client.post(
        "/api/v1/conversations", json={"model_id": "qwen2.5:7b"}, headers=bearer(token)
    )
    conv_id = resp.json()["id"]
    # force_web accepté (provider présent) mais la recherche échoue → unavailable + done.
    events = await _consume_sse(
        client, f"/api/v1/conversations/{conv_id}/messages",
        {"content": "actualité", "force_web": True}, token,
    )
    names = [e[0] for e in events]
    assert any(
        n == "web_search" and d["status"] == "unavailable" for n, d in events
    )
    assert names[-1] == "done"
