"""Connecteur « Flux RSS/Atom » (005, US2).

feedparser lit un flux ; chaque entrée devient un petit document markdown
(``# titre`` + contenu résumé/description + lien) ingéré comme ``<entry-id>.md``.
Le lien de l'entrée devient sa localisation (``meta["location"]``).

Delta (``changes``) : le curseur porte ``{seen_ids: [...]}`` borné aux 500 derniers
identifiants ; à chaque synchro, seules les entrées non vues sont émises. Un flux
malformé (feedparser ``bozo``) lève une erreur lisible. Les entrées sans date sont
acceptées (ordonnées par découverte).

Aucun secret : un flux RSS est une ressource publique.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import AsyncIterator
from typing import Any, ClassVar

from helixrag_core.connectors.base import DiscoveredItem
from helixrag_core.errors import AppError

RSS_SLUG = "rss"

_MAX_SEEN = 500
_USER_AGENT = "HelixRAG-RSS/1.0 (+https://helixrag.local)"


class RSSConfigError(AppError):
    code = "source_config_invalid"
    status = 422
    default_message = "Configuration du flux RSS invalide"


def _feed_url(config: dict[str, Any]) -> str:
    raw = config.get("feed_url")
    if not raw or not isinstance(raw, str):
        raise RSSConfigError("Le champ « feed_url » est requis.")
    return raw.strip()


def _entry_id(entry: Any) -> str:
    """Identifiant stable d'une entrée : id/guid, sinon lien, sinon hash titre."""
    for key in ("id", "guid"):
        value = entry.get(key) if hasattr(entry, "get") else None
        if value:
            return str(value)
    link = entry.get("link") if hasattr(entry, "get") else None
    if link:
        return str(link)
    title = entry.get("title", "") if hasattr(entry, "get") else ""
    return "sha1:" + hashlib.sha1(str(title).encode("utf-8")).hexdigest()


def _entry_body(entry: Any) -> str:
    """Contenu texte de l'entrée (content > summary > description)."""
    content = entry.get("content") if hasattr(entry, "get") else None
    if content:
        first = content[0] if isinstance(content, list) and content else content
        value = first.get("value") if hasattr(first, "get") else None
        if value:
            return _strip_html(str(value))
    for key in ("summary", "description"):
        value = entry.get(key) if hasattr(entry, "get") else None
        if value:
            return _strip_html(str(value))
    return ""


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"[ \t]*\n[ \t]*")


def _strip_html(raw: str) -> str:
    """Nettoyage léger : retire les balises, décode les entités, normalise l'espace."""
    import html as html_mod

    text = _TAG_RE.sub(" ", raw)
    text = html_mod.unescape(text)
    text = _WS_RE.sub("\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def _slug_for(entry_id: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", entry_id).strip("-").lower()
    digest = hashlib.sha1(entry_id.encode("utf-8")).hexdigest()[:8]
    slug = (slug or "entry")[:80]
    return f"{slug}-{digest}.md"


def _entry_markdown(entry: Any) -> str:
    title = ""
    if hasattr(entry, "get"):
        title = str(entry.get("title", "")).strip()
    if not title:
        title = "(sans titre)"
    body = _entry_body(entry)
    link = str(entry.get("link", "")).strip() if hasattr(entry, "get") else ""
    parts = [f"# {title}", ""]
    if body:
        parts.append(body)
        parts.append("")
    if link:
        parts.append(f"[Source]({link})")
        parts.append("")
    return "\n".join(parts)


def parse_feed(config: dict[str, Any]) -> Any:
    """Parse le flux (monkeypatché en test pour éviter tout réseau)."""
    import feedparser

    return feedparser.parse(_feed_url(config), agent=_USER_AGENT)


def _entries(config: dict[str, Any]) -> list[Any]:
    parsed = parse_feed(config)
    # bozo=1 avec exception → flux malformé (mais un flux valide « imparfait »
    # peut aussi lever bozo ; on n'échoue que si AUCUNE entrée n'est lisible).
    entries = list(getattr(parsed, "entries", []) or [])
    if not entries:
        bozo = getattr(parsed, "bozo", 0)
        if bozo:
            exc = getattr(parsed, "bozo_exception", None)
            raise AppError(f"Flux RSS malformé : {exc or 'contenu illisible'}")
    return entries


class RSSConnector:
    slug: ClassVar[str] = RSS_SLUG
    title: ClassVar[str] = "Flux RSS/Atom"
    description: ClassVar[str] = "Ingérer les entrées d'un flux RSS ou Atom."
    config_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "required": ["feed_url"],
        "properties": {
            "feed_url": {"type": "string", "title": "URL du flux"},
        },
    }

    def _item(self, entry: Any) -> DiscoveredItem:
        entry_id = _entry_id(entry)
        link = str(entry.get("link", "")).strip() if hasattr(entry, "get") else ""
        return DiscoveredItem(
            path=_slug_for(entry_id),
            data=_entry_markdown(entry).encode("utf-8"),
            meta={"location": link or entry_id, "entry_id": entry_id},
        )

    async def discover(self, config: dict[str, Any]) -> AsyncIterator[DiscoveredItem]:
        for entry in _entries(config):
            yield self._item(entry)

    async def fetch(self, config: dict[str, Any], path: str) -> bytes:
        for entry in _entries(config):
            if _slug_for(_entry_id(entry)) == path:
                return _entry_markdown(entry).encode("utf-8")
        raise AppError(f"Entrée RSS introuvable : {path}")

    async def changes(
        self, config: dict[str, Any], cursor: dict[str, Any] | None
    ) -> tuple[list[DiscoveredItem], dict[str, Any]]:
        """Delta par identifiant d'entrée. Seules les entrées non vues sont émises ;
        le curseur ``seen_ids`` est borné aux 500 derniers (LRU par découverte).
        """
        seen: list[str] = list((cursor or {}).get("seen_ids", []))
        seen_set = set(seen)
        items: list[DiscoveredItem] = []
        new_ids: list[str] = []
        for entry in _entries(config):
            entry_id = _entry_id(entry)
            if entry_id in seen_set:
                continue
            items.append(self._item(entry))
            new_ids.append(entry_id)
            seen_set.add(entry_id)
        # Les plus récents en tête ; on garde les 500 derniers vus.
        updated = new_ids + seen
        updated = updated[:_MAX_SEEN]
        return items, {"seen_ids": updated}

    def map_permissions(self, config: dict[str, Any]) -> dict[str, Any]:
        return {}

    @staticmethod
    def cursor_summary(cursor: dict[str, Any] | None) -> str | None:
        if not cursor:
            return None
        count = len((cursor or {}).get("seen_ids", []))
        return f"{count} entrée(s) suivie(s)"
