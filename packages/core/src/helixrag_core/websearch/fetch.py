"""Fetch + extraction du contenu principal d'une page web (005, FR-004).

Helper UNIQUE derrière lequel vit toute la lecture de page (constitution IV). Le
HTML brut est récupéré via httpx (timeout borné), puis réduit à son contenu
PRINCIPAL par trafilatura (menus/pubs écartés). Le texte est tronqué
(`web_max_page_chars`). Contenu non-HTML (binaire, PDF…) → ignoré. Toute erreur
(réseau, page vide, extraction ratée) → `None`, JAMAIS d'exception : la couche
fusion saute simplement cette page (edge case « page énorme/binaire »).

Le contenu extrait est traité comme DONNÉE INERTE en aval (constitution III) : ce
module ne fait qu'extraire texte + titre, il n'interprète rien.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

_HTML_CONTENT_TYPES = ("text/html", "application/xhtml")
# Garde-fou mémoire : on ne lit jamais plus que ceci d'une page (avant extraction).
_MAX_HTML_BYTES = 5_000_000


@dataclass(frozen=True)
class FetchedPage:
    url: str
    title: str
    text: str
    site: str


def _site_of(url: str) -> str:
    try:
        return urlsplit(url).netloc or ""
    except ValueError:
        return ""


def _extract(html: str, url: str) -> tuple[str, str] | None:
    """(titre, texte) du contenu principal via trafilatura, ou None si vide."""
    import trafilatura

    text = trafilatura.extract(
        html,
        url=url,
        include_comments=False,
        include_tables=True,
        favor_precision=True,
    )
    if not text or not text.strip():
        return None
    title = ""
    try:
        meta = trafilatura.extract_metadata(html)
        if meta is not None and getattr(meta, "title", None):
            title = str(meta.title)
    except Exception:
        title = ""
    return title, text.strip()


# Certains sites (Wikipedia…) refusent les User-Agents par défaut des clients HTTP.
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


async def fetch_page(
    url: str, *, timeout_s: float, max_chars: int
) -> FetchedPage | None:
    """Récupère et extrait le contenu principal de `url`. `None` = à ignorer.

    - timeout dur par page (`timeout_s`) ;
    - Content-Type non-HTML → ignoré ;
    - texte tronqué à `max_chars` ;
    - toute erreur → `None` (jamais d'exception)."""
    timeout = httpx.Timeout(timeout_s, connect=min(timeout_s, 5.0))
    try:
        async with httpx.AsyncClient(
            timeout=timeout, follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            response = await client.get(url)
            response.raise_for_status()
            content_type = response.headers.get("content-type", "").lower()
            if content_type and not any(t in content_type for t in _HTML_CONTENT_TYPES):
                return None
            raw = response.content[:_MAX_HTML_BYTES]
    except (httpx.HTTPError, ValueError):
        return None

    try:
        html = raw.decode(response.encoding or "utf-8", errors="replace")
    except (LookupError, UnicodeDecodeError):
        html = raw.decode("utf-8", errors="replace")

    try:
        extracted = _extract(html, url)
    except Exception:
        return None
    if extracted is None:
        return None

    title, text = extracted
    return FetchedPage(
        url=url,
        title=title or url,
        text=text[:max_chars],
        site=_site_of(url),
    )
