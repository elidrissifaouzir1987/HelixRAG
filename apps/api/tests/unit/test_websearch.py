"""websearch/ (005, T002) : providers SearXNG/Brave (réseau mocké), fetch borné.

Tous les appels réseau sont mockés via monkeypatch sur httpx.AsyncClient (respx
n'est pas une dépendance du workspace). On vérifie : le parsing des réponses, la
borne max_results, l'absence de fuite de la clé Brave, et le fetch (extraction
trafilatura, troncature, Content-Type non-HTML ignoré, erreurs → None).
"""

from __future__ import annotations

import httpx
import pytest

from helixrag_core.websearch import (
    FakeWebSearchProvider,
    WebResult,
    WebSearchError,
    fetch_page,
)
from helixrag_core.websearch.brave import BraveProvider
from helixrag_core.websearch.searxng import SearxngProvider

pytestmark = pytest.mark.asyncio


class _FakeAsyncClient:
    """Remplace httpx.AsyncClient : renvoie une réponse fabriquée par un handler."""

    def __init__(self, handler, **_kw) -> None:
        self._handler = handler

    async def __aenter__(self) -> _FakeAsyncClient:
        return self

    async def __aexit__(self, *exc) -> None:
        return None

    async def get(self, url, *, params=None, headers=None) -> httpx.Response:
        return self._handler(url, params or {}, headers or {})


def _patch_client(monkeypatch: pytest.MonkeyPatch, handler) -> None:
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: _FakeAsyncClient(handler, **kw)
    )


# ── Fournisseurs ──────────────────────────────────────────────────────────────


async def test_searxng_parses_and_bounds(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(url, params, headers):
        assert params["format"] == "json"
        return httpx.Response(
            200,
            json={
                "results": [
                    {"url": f"https://a{i}.test/p", "title": f"T{i}", "content": f"c{i}"}
                    for i in range(10)
                ]
            },
            request=httpx.Request("GET", url),
        )

    _patch_client(monkeypatch, handler)
    provider = SearxngProvider(base_url="https://searx.test/", timeout_s=5.0)
    results = await provider.search("axway securetransport", max_results=3)
    assert len(results) == 3
    assert results[0].url == "https://a0.test/p"
    assert results[0].site == "a0.test"
    assert results[0].snippet == "c0"


async def test_searxng_error_raises_websearcherror(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def handler(url, params, headers):
        return httpx.Response(500, request=httpx.Request("GET", url))

    _patch_client(monkeypatch, handler)
    provider = SearxngProvider(base_url="https://searx.test", timeout_s=5.0)
    with pytest.raises(WebSearchError):
        await provider.search("q", max_results=5)


async def test_brave_sends_token_and_never_leaks_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, object] = {}

    def handler(url, params, headers):
        seen["headers"] = headers
        return httpx.Response(
            200,
            json={
                "web": {
                    "results": [
                        {
                            "url": "https://x.test/a",
                            "title": "X",
                            "description": "desc",
                        }
                    ]
                }
            },
            request=httpx.Request("GET", url),
        )

    _patch_client(monkeypatch, handler)
    provider = BraveProvider(api_key="brave-secret-key", timeout_s=5.0)
    results = await provider.search("q", max_results=5)
    assert seen["headers"]["X-Subscription-Token"] == "brave-secret-key"
    assert results[0].url == "https://x.test/a"
    assert results[0].snippet == "desc"


async def test_brave_error_message_excludes_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def handler(url, params, headers):
        return httpx.Response(429, request=httpx.Request("GET", url))

    _patch_client(monkeypatch, handler)
    provider = BraveProvider(api_key="brave-secret-key", timeout_s=5.0)
    with pytest.raises(WebSearchError) as exc:
        await provider.search("q", max_results=5)
    assert "brave-secret-key" not in str(exc.value)


async def test_fake_provider_counts_queries() -> None:
    provider = FakeWebSearchProvider()
    assert provider.queries == []
    results = await provider.search("hello world", max_results=2)
    assert len(results) == 2
    assert provider.queries == ["hello world"]


async def test_fake_provider_fail() -> None:
    provider = FakeWebSearchProvider(fail=True)
    with pytest.raises(WebSearchError):
        await provider.search("q", max_results=3)


# ── Fetch ─────────────────────────────────────────────────────────────────────


def _patch_fetch(monkeypatch: pytest.MonkeyPatch, response: httpx.Response) -> None:
    class _Client:
        def __init__(self, **_kw) -> None: ...
        async def __aenter__(self) -> _Client:
            return self
        async def __aexit__(self, *exc) -> None:
            return None
        async def get(self, url) -> httpx.Response:
            return response

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: _Client(**kw))


async def test_fetch_extracts_and_truncates(monkeypatch: pytest.MonkeyPatch) -> None:
    body = (
        "<html><head><title>Ma Page</title></head><body>"
        "<nav>menu à ignorer</nav>"
        "<article><h1>Titre</h1>"
        + "<p>" + ("Contenu principal important. " * 200) + "</p>"
        + "</article></body></html>"
    )
    resp = httpx.Response(
        200,
        content=body.encode("utf-8"),
        headers={"content-type": "text/html; charset=utf-8"},
        request=httpx.Request("GET", "https://site.test/page"),
    )
    _patch_fetch(monkeypatch, resp)
    page = await fetch_page("https://site.test/page", timeout_s=5.0, max_chars=100)
    assert page is not None
    assert page.site == "site.test"
    assert len(page.text) <= 100
    assert "Contenu principal" in page.text


async def test_fetch_ignores_non_html(monkeypatch: pytest.MonkeyPatch) -> None:
    resp = httpx.Response(
        200,
        content=b"%PDF-1.7 binary",
        headers={"content-type": "application/pdf"},
        request=httpx.Request("GET", "https://site.test/f.pdf"),
    )
    _patch_fetch(monkeypatch, resp)
    page = await fetch_page("https://site.test/f.pdf", timeout_s=5.0, max_chars=1000)
    assert page is None


async def test_fetch_network_error_returns_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Client:
        def __init__(self, **_kw) -> None: ...
        async def __aenter__(self) -> _Client:
            return self
        async def __aexit__(self, *exc) -> None:
            return None
        async def get(self, url):
            raise httpx.ConnectError("boom")

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: _Client(**kw))
    page = await fetch_page("https://x.test", timeout_s=5.0, max_chars=1000)
    assert page is None


async def test_fetch_empty_extraction_returns_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resp = httpx.Response(
        200,
        content=b"<html><body></body></html>",
        headers={"content-type": "text/html"},
        request=httpx.Request("GET", "https://site.test/empty"),
    )
    _patch_fetch(monkeypatch, resp)
    page = await fetch_page("https://site.test/empty", timeout_s=5.0, max_chars=1000)
    assert page is None


def test_webresult_is_frozen() -> None:
    import dataclasses

    r = WebResult(url="u", title="t", snippet="s", site="x")
    with pytest.raises(dataclasses.FrozenInstanceError):
        r.url = "y"  # type: ignore[misc]
