"""Interface de fournisseur de recherche web (005, FR-001, constitution IV).

`WebSearchProvider` : un Protocol `search(query, max_results) -> list[WebResult]`.
Deux implémentations concrètes (SearXNG, Brave) importées PARESSEUSEMENT depuis
`build_web_provider`. `FakeWebSearchProvider` sert les tests (déterministe, réseau
nul) et compte ses appels pour prouver « zéro requête web » (SC-002).

`build_web_provider(session, settings)` lit le réglage `web` de `app_settings`
(provider + searxng_url) et, pour Brave, la clé chiffrée dans `llm_credentials`
(provider "brave"). Renvoie `None` si aucun fournisseur n'est configuré : le chat
reste alors 100 % local (aucune bascule possible).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.config import Settings

# Provider "virtuel" sous lequel la clé Brave est stockée dans llm_credentials.
BRAVE_CREDENTIAL_PROVIDER = "brave"
# Clé du réglage web dans app_settings.
WEB_SETTINGS_KEY = "web"


class WebSearchError(RuntimeError):
    """Échec d'une recherche web (réseau, quota, réponse invalide).

    Le message est SÛR à afficher (jamais de clé/jeton) — la couche fusion le
    convertit en `web_search {unavailable}` et poursuit en interne seul (edge case)."""


@dataclass(frozen=True)
class WebResult:
    """Un résultat de recherche web (avant fetch de la page)."""

    url: str
    title: str
    snippet: str
    site: str


@runtime_checkable
class WebSearchProvider(Protocol):
    async def search(self, query: str, max_results: int) -> list[WebResult]:
        """Renvoie jusqu'à `max_results` résultats. Lève `WebSearchError` en cas
        d'échec (jamais d'exception fuyant un secret)."""
        ...


class FakeWebSearchProvider:
    """Fournisseur déterministe pour les tests (aucun réseau, R1/SC-002).

    Renvoie des résultats fabriqués à partir de la requête (ou un script fixe), et
    ENREGISTRE chaque requête dans `self.queries` — un test « zéro requête web »
    vérifie donc simplement `provider.queries == []`. `fail` simule une panne/quota."""

    def __init__(
        self,
        *,
        results: list[WebResult] | None = None,
        fail: bool = False,
    ) -> None:
        self._results = results
        self._fail = fail
        self.queries: list[str] = []

    async def search(self, query: str, max_results: int) -> list[WebResult]:
        self.queries.append(query)
        if self._fail:
            raise WebSearchError("fournisseur web indisponible (simulé)")
        if self._results is not None:
            return self._results[:max_results]
        # Résultats dérivés déterministes.
        return [
            WebResult(
                url=f"https://example.test/{i}?q={query.replace(' ', '+')}",
                title=f"Résultat {i} pour {query}",
                snippet=f"Extrait déterministe {i} concernant {query}.",
                site="example.test",
            )
            for i in range(1, max_results + 1)
        ]


async def _web_settings(session: AsyncSession) -> dict[str, object]:
    """Réglage web courant depuis app_settings (dict vide si absent)."""
    from helixrag_core.services.app_settings_service import get_setting

    value = await get_setting(session, WEB_SETTINGS_KEY)
    return value if isinstance(value, dict) else {}


async def build_web_provider(
    session: AsyncSession, settings: Settings
) -> WebSearchProvider | None:
    """Construit le fournisseur configuré (SearXNG/Brave), sinon `None`.

    Lecture : `app_settings["web"]` porte `{provider, searxng_url}` ; la clé Brave
    (secret) vient de `llm_credentials` (provider "brave", Fernet). Un `provider`
    absent/"none", ou une configuration incomplète (SearXNG sans URL, Brave sans
    clé), renvoie `None` — le web est alors proprement indisponible (FR-001)."""
    config = await _web_settings(session)
    provider = config.get("provider")

    if provider == "searxng":
        from helixrag_core.websearch.searxng import SearxngProvider

        url = config.get("searxng_url")
        if not isinstance(url, str) or not url.strip():
            return None
        return SearxngProvider(
            base_url=url.strip(), timeout_s=settings.web_fetch_timeout_s
        )

    if provider == "brave":
        from helixrag_core.llm import credentials as creds
        from helixrag_core.websearch.brave import BraveProvider

        try:
            api_key, _ = await creds.credential_for(
                session, settings, BRAVE_CREDENTIAL_PROVIDER
            )
        except Exception:
            return None
        if not api_key:
            return None
        return BraveProvider(api_key=api_key, timeout_s=settings.web_fetch_timeout_s)

    return None
