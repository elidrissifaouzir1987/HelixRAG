"""Fournisseur SearXNG (auto-hébergeable) — GET /search?format=json (005, FR-001).

SearXNG est une méta-recherche libre, déployable en compose ; toute instance de
confiance convient (URL configurée en admin). Aucune clé requise.
"""

from __future__ import annotations

from urllib.parse import urlsplit

import httpx

from helixrag_core.websearch.fetch import USER_AGENT
from helixrag_core.websearch.provider import WebResult, WebSearchError


def _site_of(url: str) -> str:
    try:
        return urlsplit(url).netloc or ""
    except ValueError:
        return ""


class SearxngProvider:
    def __init__(self, *, base_url: str, timeout_s: float) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = httpx.Timeout(timeout_s, connect=min(timeout_s, 5.0))

    async def search(self, query: str, max_results: int) -> list[WebResult]:
        params = {"q": query, "format": "json"}
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, headers={"User-Agent": USER_AGENT}
            ) as client:
                response = await client.get(f"{self._base_url}/search", params=params)
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise WebSearchError(f"SearXNG injoignable ou réponse invalide : {exc}") from exc

        raw = payload.get("results") if isinstance(payload, dict) else None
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
            raw_snippet = item.get("content")
            snippet = raw_snippet if isinstance(raw_snippet, str) else ""
            results.append(
                WebResult(url=url, title=title, snippet=snippet, site=_site_of(url))
            )
            if len(results) >= max_results:
                break
        return results
