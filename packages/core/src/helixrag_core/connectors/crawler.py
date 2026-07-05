"""Connecteur « Crawler web ciblé » (005, R3, US2).

BFS borné sur un ou plusieurs URLs de départ : profondeur max, restriction aux
domaines autorisés, plafond dur de pages, respect obligatoire de robots.txt
(urllib.robotparser). Chaque page HTML est réduite à son contenu principal par
trafilatura (titre + texte) et rendue en petit markdown ingéré comme
``<slug>.md`` ; l'URL de la page devient sa localisation (``meta["location"]``).

Le contenu web est une donnée inerte (constitution III) : seuls le titre et le
texte principal extraits sont exploités, jamais le HTML brut ni ses instructions.

Delta (``changes``) : le curseur porte ``{url_hashes: {url: content_hash}}``. Un
re-crawl compare les hash du texte extrait → pages nouvelles / modifiées
réingérées, pages disparues retirées (``meta["deleted"]``). Les erreurs réseau par
page sont tolérées (comptées ``failed`` dans le meta du run) ; seul un site de
départ injoignable fait échouer le run entier.

Aucun secret : le crawler ne lit que des ressources publiques.
"""

from __future__ import annotations

import hashlib
import re
from collections import deque
from collections.abc import AsyncIterator
from html.parser import HTMLParser
from typing import Any, ClassVar
from urllib.parse import urldefrag, urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import httpx

from helixrag_core.connectors.base import DiscoveredItem
from helixrag_core.errors import AppError

CRAWLER_SLUG = "crawler"

_DEFAULT_MAX_DEPTH = 2
_DEFAULT_MAX_PAGES = 100
_USER_AGENT = "HelixRAG-Crawler/1.0 (+https://helixrag.local)"


class CrawlerConfigError(AppError):
    code = "source_config_invalid"
    status = 422
    default_message = "Configuration du crawler invalide"


# ── Configuration ─────────────────────────────────────────────────────────────


def _start_urls(config: dict[str, Any]) -> list[str]:
    raw = config.get("start_urls")
    if isinstance(raw, str):
        raw = [raw]
    if not raw or not isinstance(raw, list):
        raise CrawlerConfigError("Le champ « start_urls » est requis (liste d'URLs).")
    urls: list[str] = []
    for url in raw:
        if not isinstance(url, str) or not url.strip():
            continue
        parsed = urlparse(url.strip())
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise CrawlerConfigError(f"URL de départ invalide : {url!r}")
        urls.append(canonicalize(url.strip()))
    if not urls:
        raise CrawlerConfigError("Aucune URL de départ valide.")
    return urls


def _max_depth(config: dict[str, Any]) -> int:
    value = config.get("max_depth", _DEFAULT_MAX_DEPTH)
    try:
        depth = int(value)
    except (TypeError, ValueError):
        raise CrawlerConfigError("« max_depth » doit être un entier.") from None
    return max(0, depth)


def _allowed_domains(config: dict[str, Any], start_urls: list[str]) -> set[str]:
    raw = config.get("allowed_domains")
    if raw:
        if isinstance(raw, str):
            raw = [raw]
        return {d.lower().lstrip(".") for d in raw if isinstance(d, str) and d.strip()}
    # Défaut : les domaines des URLs de départ.
    return {urlparse(u).netloc.lower() for u in start_urls}


def _max_pages(config: dict[str, Any], hard_cap: int) -> int:
    value = config.get("max_pages", _DEFAULT_MAX_PAGES)
    try:
        requested = int(value)
    except (TypeError, ValueError):
        requested = _DEFAULT_MAX_PAGES
    requested = max(1, requested)
    return min(requested, hard_cap)


def _hard_cap(config: dict[str, Any]) -> int:
    cap = config.get("_crawler_max_pages")
    try:
        return max(1, int(cap)) if cap is not None else _DEFAULT_MAX_PAGES
    except (TypeError, ValueError):
        return _DEFAULT_MAX_PAGES


def _timeout(config: dict[str, Any]) -> float:
    raw = config.get("_crawler_fetch_timeout_s", 10.0)
    try:
        return max(0.1, float(raw))
    except (TypeError, ValueError):
        return 10.0


# ── Canonicalisation d'URL ────────────────────────────────────────────────────


def canonicalize(url: str) -> str:
    """URL canonique pour la déduplication.

    - schéma/hôte en minuscules ;
    - fragment (#...) retiré ;
    - chemin vide → « / » ; sinon trailing slash retiré (sauf racine) ;
    - query préservée (elle change le contenu), fragment jamais.
    """
    url, _frag = urldefrag(url)
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
        if not path:
            path = "/"
    return urlunparse((scheme, netloc, path, parsed.params, parsed.query, ""))


def _slug_for(url: str) -> str:
    """Nom de fichier .md stable et déterministe dérivé de l'URL canonique."""
    parsed = urlparse(url)
    base = (parsed.netloc + parsed.path).strip("/")
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", base).strip("-").lower()
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:8]
    slug = (slug or "page")[:80]
    return f"{slug}-{digest}.md"


# ── Extraction de liens (même domaine, <a href>) ─────────────────────────────


class _LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        for name, value in attrs:
            if name == "href" and value:
                self.hrefs.append(value)


def _extract_links(html: str, base_url: str, allowed: set[str]) -> list[str]:
    parser = _LinkParser()
    try:
        parser.feed(html)
    except Exception:
        return []
    links: list[str] = []
    seen: set[str] = set()
    for href in parser.hrefs:
        href = href.strip()
        if not href or href.startswith(("mailto:", "javascript:", "tel:", "#")):
            continue
        absolute = urljoin(base_url, href)
        parsed = urlparse(absolute)
        if parsed.scheme not in ("http", "https"):
            continue
        if parsed.netloc.lower() not in allowed:
            continue
        canon = canonicalize(absolute)
        if canon not in seen:
            seen.add(canon)
            links.append(canon)
    return links


# ── Extraction de contenu (trafilatura) ──────────────────────────────────────


def extract_markdown(html: str, url: str) -> tuple[str, str] | None:
    """(markdown, text) du contenu principal ; None si rien d'exploitable.

    ``text`` sert au hash de delta (indépendant du rendu markdown).
    """
    import trafilatura

    text = trafilatura.extract(
        html,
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
            title = str(meta.title).strip()
    except Exception:
        title = ""
    if not title:
        title = urlparse(url).path.strip("/").split("/")[-1] or urlparse(url).netloc
    body = text.strip()
    # L'URL source est embarquée dans le document (localisation citable) ; le hash
    # de delta ne porte que sur le texte extrait (indépendant de ce préambule).
    markdown = f"# {title}\n\n<{url}>\n\n{body}\n"
    return markdown, body


# ── robots.txt ────────────────────────────────────────────────────────────────


def _robots_for(client: httpx.Client, base_url: str) -> RobotFileParser:
    parsed = urlparse(base_url)
    robots_url = urlunparse((parsed.scheme, parsed.netloc, "/robots.txt", "", "", ""))
    rp = RobotFileParser()
    rp.set_url(robots_url)
    try:
        resp = client.get(robots_url)
        if resp.status_code == 200:
            rp.parse(resp.text.splitlines())
        else:
            # Pas de robots.txt (4xx) → tout autorisé ; 5xx → prudence, tout permis.
            rp.parse([])
    except Exception:
        rp.parse([])
    return rp


def _allowed_by_robots(robots: dict[str, RobotFileParser], url: str) -> bool:
    netloc = urlparse(url).netloc.lower()
    rp = robots.get(netloc)
    if rp is None:
        return True
    try:
        return rp.can_fetch(_USER_AGENT, url)
    except Exception:
        return True


# ── Crawl (BFS borné) ─────────────────────────────────────────────────────────


def _crawl(config: dict[str, Any]) -> dict[str, tuple[str, str]]:
    """Exécute le BFS et retourne {url_canonique: (markdown, text)} des pages
    HTML exploitées. Lève AppError si TOUS les sites de départ sont injoignables.
    """
    start_urls = _start_urls(config)
    max_depth = _max_depth(config)
    allowed = _allowed_domains(config, start_urls)
    max_pages = _max_pages(config, _hard_cap(config))
    timeout = _timeout(config)

    pages: dict[str, tuple[str, str]] = {}
    visited: set[str] = set()
    queue: deque[tuple[str, int]] = deque((u, 0) for u in start_urls)
    robots_cache: dict[str, RobotFileParser] = {}
    failed = 0
    reachable_start = False

    with httpx.Client(
        follow_redirects=True,
        timeout=timeout,
        headers={"User-Agent": _USER_AGENT},
    ) as client:
        while queue and len(pages) < max_pages:
            url, depth = queue.popleft()
            if url in visited:
                continue
            visited.add(url)

            netloc = urlparse(url).netloc.lower()
            if netloc not in allowed:
                continue
            if netloc not in robots_cache:
                robots_cache[netloc] = _robots_for(client, url)
            if not _allowed_by_robots(robots_cache, url):
                continue

            is_start = url in start_urls
            try:
                resp = client.get(url)
            except Exception:
                failed += 1
                continue
            if is_start:
                reachable_start = True
            if resp.status_code >= 400:
                failed += 1
                continue
            content_type = resp.headers.get("content-type", "").lower()
            if "html" not in content_type:
                # Pages non-HTML ignorées.
                continue

            html = resp.text
            extracted = extract_markdown(html, url)
            if extracted is not None and len(pages) < max_pages:
                pages[url] = extracted

            if depth < max_depth:
                for link in _extract_links(html, url, allowed):
                    if link not in visited:
                        queue.append((link, depth + 1))

    if not reachable_start and not pages:
        raise AppError(
            "Crawler : aucun site de départ n'a pu être atteint "
            f"({failed} requête(s) en échec)."
        )
    return pages


class CrawlerConnector:
    slug: ClassVar[str] = CRAWLER_SLUG
    title: ClassVar[str] = "Crawler web"
    description: ClassVar[str] = (
        "Explorer un site (profondeur et domaine bornés, robots.txt respecté)."
    )
    config_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "required": ["start_urls"],
        "properties": {
            "start_urls": {
                "type": "array",
                "items": {"type": "string"},
                "title": "URLs de départ",
            },
            "max_depth": {
                "type": "integer",
                "title": "Profondeur maximale",
                "default": _DEFAULT_MAX_DEPTH,
                "minimum": 0,
            },
            "allowed_domains": {
                "type": "array",
                "items": {"type": "string"},
                "title": "Domaines autorisés (défaut : domaines des URLs de départ)",
            },
            "max_pages": {
                "type": "integer",
                "title": "Plafond de pages",
                "default": _DEFAULT_MAX_PAGES,
                "minimum": 1,
            },
        },
    }

    def _item(self, url: str, markdown: str) -> DiscoveredItem:
        return DiscoveredItem(
            path=_slug_for(url),
            data=markdown.encode("utf-8"),
            meta={"location": url},
        )

    async def discover(self, config: dict[str, Any]) -> AsyncIterator[DiscoveredItem]:
        for url, (markdown, _text) in _crawl(config).items():
            yield self._item(url, markdown)

    async def fetch(self, config: dict[str, Any], path: str) -> bytes:
        for url, (markdown, _text) in _crawl(config).items():
            if _slug_for(url) == path:
                return markdown.encode("utf-8")
        raise AppError(f"Page introuvable au crawl : {path}")

    async def changes(
        self, config: dict[str, Any], cursor: dict[str, Any] | None
    ) -> tuple[list[DiscoveredItem], dict[str, Any]]:
        """Re-crawl : delta par hash du texte extrait. Pages nouvelles/modifiées →
        items ; pages disparues → suppression (``meta["deleted"]``).
        """
        previous: dict[str, str] = (cursor or {}).get("url_hashes", {})
        pages = _crawl(config)
        current: dict[str, str] = {}
        items: list[DiscoveredItem] = []
        for url, (markdown, text) in pages.items():
            content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
            current[url] = content_hash
            if previous.get(url) != content_hash:
                items.append(self._item(url, markdown))
        for url in previous:
            if url not in current:
                items.append(
                    DiscoveredItem(
                        path=_slug_for(url),
                        data=b"",
                        meta={"deleted": True, "location": url},
                    )
                )
        return items, {"url_hashes": current}

    def map_permissions(self, config: dict[str, Any]) -> dict[str, Any]:
        return {}

    @staticmethod
    def cursor_summary(cursor: dict[str, Any] | None) -> str | None:
        if not cursor:
            return None
        count = len((cursor or {}).get("url_hashes", {}))
        return f"{count} page(s) suivie(s)"
