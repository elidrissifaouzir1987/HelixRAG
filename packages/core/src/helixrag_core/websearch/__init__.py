"""Recherche web agentique (005, R1) — interface + implémentations + fetch.

`WebSearchProvider` (constitution IV) : une interface, ≥2 implémentations
(SearXNG auto-hébergeable, Brave Search API commerciale) ; aucune n'est requise
pour le fonctionnement local (constitution I). Le fetch/extraction (trafilatura)
vit derrière un helper unique `fetch_page`.
"""

from __future__ import annotations

from helixrag_core.websearch.fetch import FetchedPage, fetch_page
from helixrag_core.websearch.provider import (
    FakeWebSearchProvider,
    WebResult,
    WebSearchError,
    WebSearchProvider,
    build_web_provider,
)

__all__ = [
    "FakeWebSearchProvider",
    "FetchedPage",
    "WebResult",
    "WebSearchError",
    "WebSearchProvider",
    "build_web_provider",
    "fetch_page",
]
