"""Fusion web dans le chat (005, R1/R2, US1) — bascule sous seuil de confiance.

Après le rerank interne, décide s'il faut COMPLÉTER la réponse par le web :

    bascule  ⇔  (top_score < web_confidence_threshold ∧ conversation.web_enabled
                 ∧ provider web construit)  OU  force_web

Quand la bascule joue (`run_web_fusion`) :
1. émet `web_search {status: searching, queries}` ;
2. `provider.search(query)` → fetch des top `web_max_results` pages EN PARALLÈLE
   (gather, timeouts par page) ;
3. les pages lues deviennent des `WebPassage` (données inertes étiquetées « source
   web », constitution III), numérotées À LA SUITE des passages internes ;
4. émet `web_search {status: done, results}`.

Provider en panne / quota (`WebSearchError`) → `web_search {status: unavailable}` et
AUCUN passage web : la réponse continue en interne seul (jamais d'échec — edge case).

Les requêtes émises et les URLs lues sont tracées (answer_traces, FR-004) via le
retour `WebFusionOutcome.trace`.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from helixrag_core.config import Settings
from helixrag_core.retrieval.service import RetrievedPassage
from helixrag_core.websearch.fetch import fetch_page
from helixrag_core.websearch.provider import WebResult, WebSearchError, WebSearchProvider


@dataclass(frozen=True)
class WebPassage:
    """Pseudo-passage web : lu depuis une page, cité comme une source (chunk_id NULL)."""

    url: str
    title: str
    site: str
    text: str
    snippet: str


@dataclass
class WebFusionTrace:
    """Traçabilité admin (FR-004) : requêtes émises + URLs effectivement lues."""

    queries: list[str] = field(default_factory=list)
    urls_read: list[str] = field(default_factory=list)
    status: str = "skipped"  # skipped | done | unavailable


def should_trigger_web(
    passages: list[RetrievedPassage],
    *,
    web_enabled: bool,
    force_web: bool,
    provider: WebSearchProvider | None,
    settings: Settings,
) -> bool:
    """Décide de la bascule web (R1). `force_web` implique l'activation ponctuelle.

    Sans provider construit, jamais de bascule (web proprement indisponible). Sinon :
    - force_web → toujours (« Étendre au web ») ;
    - sinon, seulement si web activé pour la conversation ET la confiance interne est
      SOUS le seuil (le meilleur score de rerank < web_confidence_threshold).
    Un corpus confiant (top_score ≥ seuil) NE déclenche RIEN (SC-002)."""
    if provider is None:
        return False
    if force_web:
        return True
    if not web_enabled:
        return False
    # Bascule automatique par défaut : le corpus n'a RIEN retenu (échelle du
    # reranker : une table pertinente ≈ 0,01 — un seuil absolu élevé déclencherait
    # le web sur des réponses internes valides, vu en live). Le seuil reste un
    # réglage avancé (0.0 = désactivé).
    if not passages:
        return True
    top_score = max((p.score for p in passages), default=0.0)
    return top_score < settings.web_confidence_threshold


def _snippet(text: str) -> str:
    return " ".join(text.split())[:500]


async def _fetch_all(
    results: list[WebResult], *, timeout_s: float, max_chars: int
) -> list[WebPassage]:
    """Fetch EN PARALLÈLE (gather) des pages ; pages illisibles sautées proprement."""
    async def _one(result: WebResult) -> WebPassage | None:
        page = await fetch_page(result.url, timeout_s=timeout_s, max_chars=max_chars)
        if page is None:
            return None
        # Titre/site de la page si disponibles, sinon ceux du résultat de recherche.
        return WebPassage(
            url=page.url,
            title=page.title or result.title,
            site=page.site or result.site,
            text=page.text,
            snippet=result.snippet or _snippet(page.text),
        )

    gathered = await asyncio.gather(*(_one(r) for r in results))
    return [p for p in gathered if p is not None]


@dataclass
class WebFusionOutcome:
    web_passages: list[WebPassage]
    trace: WebFusionTrace


async def run_web_fusion(
    query: str,
    *,
    provider: WebSearchProvider,
    settings: Settings,
) -> AsyncIterator[tuple[str, object]]:
    """Exécute la bascule web et streame les événements SSE `web_search`.

    Émet des `("web_search", data)` réels PLUS un marqueur interne final
    `("__web_outcome__", WebFusionOutcome)` porteur des passages web et de la trace.
    Ne lève jamais : une panne/quota devient `web_search {unavailable}` + 0 passage."""
    trace = WebFusionTrace(queries=[query])
    yield ("web_search", {"status": "searching", "queries": [query]})

    try:
        results = await provider.search(query, settings.web_max_results)
    except WebSearchError:
        trace.status = "unavailable"
        yield ("web_search", {"status": "unavailable", "queries": [query]})
        yield ("__web_outcome__", WebFusionOutcome(web_passages=[], trace=trace))
        return
    except Exception:
        # Robustesse défensive : toute exception inattendue = indisponible, jamais
        # d'échec du chat (edge case « provider en panne »).
        trace.status = "unavailable"
        yield ("web_search", {"status": "unavailable", "queries": [query]})
        yield ("__web_outcome__", WebFusionOutcome(web_passages=[], trace=trace))
        return

    web_passages = await _fetch_all(
        results,
        timeout_s=settings.web_fetch_timeout_s,
        max_chars=settings.web_max_page_chars,
    )
    trace.urls_read = [p.url for p in web_passages]
    trace.status = "done"
    yield ("web_search", {"status": "done", "results": len(web_passages)})
    yield ("__web_outcome__", WebFusionOutcome(web_passages=web_passages, trace=trace))
