"""Fournisseur Brave Search API (commercial) — X-Subscription-Token (005, FR-001).

Clé admin (chiffrée Fernet dans llm_credentials, provider "brave"). Endpoint
`GET https://api.search.brave.com/res/v1/web/search?q=...`.
"""

from __future__ import annotations

from urllib.parse import urlsplit

import httpx

from helixrag_core.websearch.provider import WebResult, WebSearchError

_BRAVE_ENDPOINT = "https://api.search.brave.com/res/v1/web/search"


def _site_of(url: str) -> str:
    try:
        return urlsplit(url).netloc or ""
    except ValueError:
        return ""


class BraveProvider:
    def __init__(self, *, api_key: str, timeout_s: float) -> None:
        self._api_key = api_key
        self._timeout = httpx.Timeout(timeout_s, connect=min(timeout_s, 5.0))

    async def search(self, query: str, max_results: int) -> list[WebResult]:
        headers = {
            "Accept": "application/json",
            "X-Subscription-Token": self._api_key,
        }
        params = {"q": query, "count": str(max_results)}
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.get(
                    _BRAVE_ENDPOINT, params=params, headers=headers
                )
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            # Message SÛR : n'inclut jamais le token (FR-006/FR-004).
            raise WebSearchError(f"Brave Search indisponible : {type(exc).__name__}") from exc

        web = payload.get("web") if isinstance(payload, dict) else None
        raw = web.get("results") if isinstance(web, dict) else None
        if not isinstance(raw, list):
            return []
        results: list[WebResult] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            url = item.get("url")
            if not isinstance(url, str) or not url:
                continue
            raw_title = item.get("title")
            title = raw_title if isinstance(raw_title, str) else url
            raw_snippet = item.get("description")
            snippet = raw_snippet if isinstance(raw_snippet, str) else ""
            results.append(
                WebResult(url=url, title=title, snippet=snippet, site=_site_of(url))
            )
            if len(results) >= max_results:
                break
        return results
