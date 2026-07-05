"""Corrélations transverses (T004, FR-004/005/006) — 100 % locales, autorisées.

Trois requêtes, toutes filtrées par les collections du user (R1, réutilisent la
projection autorisée) :

- `timeline(entity)` : documents/passages mentionnant l'entité, ORDONNÉS par date.
  La date provient de `documents.meta` (clés date/created/modified ISO) ; repli
  sur `documents.created_at` (date d'ingestion). `date_source` = "source" | "ingestion".
- `entity_map(entity)` : voisinage 1-2 sauts pondéré — délégué à `projection.entity_map`.
- `related(document)` : documents classés par force de lien (entités partagées
  pondérées + lien de version + co-mentions), avec `reasons` détaillées.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.graph.projection import (
    GraphResult,
    _allowed_chunks_query,
    entity_map,
)
from helixrag_core.models.document import Chunk, Document
from helixrag_core.models.entity import ChunkEntity
from helixrag_core.models.user import User

__all__ = ["GraphResult", "entity_map", "related", "timeline"]

# Clés de `documents.meta` à sonder pour une date source (ordre de préférence).
_DATE_KEYS = ("date", "created", "modified", "published", "issued", "datetime")


# ── Timeline ─────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class TimelinePassage:
    chunk_id: uuid.UUID
    snippet: str
    section_path: list[str]
    page: int | None
    t0: float | None


@dataclass(frozen=True)
class TimelineItem:
    date: datetime
    date_source: str  # "source" | "ingestion"
    document_id: uuid.UUID
    document_title: str
    doc_type: str
    passages: list[TimelinePassage]


def _parse_iso(value: object) -> datetime | None:
    """Parse une valeur meta en datetime naïf UTC ; None si non parsable."""
    if isinstance(value, datetime):
        return value.replace(tzinfo=None) if value.tzinfo else value
    if not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw:
        return None
    # Tolère le suffixe Z (UTC) et les dates seules (YYYY-MM-DD).
    candidate = raw.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        # Repli : date seule au format ISO.
        try:
            parsed = datetime.strptime(raw[:10], "%Y-%m-%d")
        except ValueError:
            return None
    return parsed.replace(tzinfo=None) if parsed.tzinfo else parsed


def _document_date(document: Document) -> tuple[datetime, str]:
    """Date d'un document : meta source si trouvée, sinon date d'ingestion.

    Retourne (date, "source"|"ingestion").
    """
    meta = document.meta or {}
    for key in _DATE_KEYS:
        if key in meta:
            parsed = _parse_iso(meta[key])
            if parsed is not None:
                return parsed, "source"
    return document.created_at, "ingestion"


def _snippet(text: str, limit: int = 240) -> str:
    return " ".join(text.split())[:limit]


async def timeline(
    session: AsyncSession, user: User, entity_id: uuid.UUID
) -> list[TimelineItem]:
    """Chronologie d'une entité : passages autorisés groupés par document, ordonnés
    par date (source sinon ingestion). Liste vide propre si aucune mention (FR-004)."""
    allowed = _allowed_chunks_query(user).subquery()
    rows = (
        await session.execute(
            select(
                Chunk.id, Chunk.text, Chunk.section_path, Chunk.page, Chunk.t0,
                allowed.c.document_id, allowed.c.title, allowed.c.doc_type,
            )
            .join(allowed, allowed.c.id == Chunk.id)
            .join(ChunkEntity, ChunkEntity.chunk_id == Chunk.id)
            .where(ChunkEntity.entity_id == entity_id)
        )
    ).all()

    by_doc: dict[uuid.UUID, list[TimelinePassage]] = defaultdict(list)
    doc_info: dict[uuid.UUID, tuple[str, str]] = {}
    seen: set[uuid.UUID] = set()
    for chunk_id, text, section_path, page, t0, doc_id, title, doc_type in rows:
        if chunk_id in seen:
            continue
        seen.add(chunk_id)
        by_doc[doc_id].append(
            TimelinePassage(
                chunk_id=chunk_id, snippet=_snippet(text),
                section_path=list(section_path or []), page=page, t0=t0,
            )
        )
        doc_info[doc_id] = (title, str(doc_type))

    if not by_doc:
        return []

    documents = {
        d.id: d
        for d in await session.scalars(
            select(Document).where(Document.id.in_(list(by_doc)))
        )
    }

    items: list[TimelineItem] = []
    for doc_id, passages in by_doc.items():
        document = documents.get(doc_id)
        if document is None:
            continue
        date, source = _document_date(document)
        title, doc_type = doc_info[doc_id]
        passages.sort(key=lambda p: (p.page or 0, p.t0 or 0.0))
        items.append(
            TimelineItem(
                date=date, date_source=source, document_id=doc_id,
                document_title=title, doc_type=doc_type, passages=passages,
            )
        )
    items.sort(key=lambda it: it.date)
    return items


# ── Related documents ────────────────────────────────────────────────────────


@dataclass(frozen=True)
class RelatedReason:
    type: str  # "shared_entities" | "version" | "co_mention"
    detail: str


@dataclass(frozen=True)
class RelatedDocument:
    document_id: uuid.UUID
    title: str
    doc_type: str
    strength: float
    reasons: list[RelatedReason] = field(default_factory=list)


async def _entities_per_document(
    session: AsyncSession, user: User
) -> tuple[
    dict[uuid.UUID, dict[uuid.UUID, int]],  # doc_id -> {entity_id: mention_count}
    dict[uuid.UUID, tuple[str, str]],  # doc_id -> (title, doc_type)
]:
    """Compte les mentions par (document, entité) sur les chunks AUTORISÉS."""
    allowed = _allowed_chunks_query(user).subquery()
    rows = (
        await session.execute(
            select(
                allowed.c.document_id, allowed.c.title, allowed.c.doc_type,
                ChunkEntity.entity_id, Chunk.id,
            )
            .join(Chunk, Chunk.id == allowed.c.id)
            .join(ChunkEntity, ChunkEntity.chunk_id == Chunk.id)
        )
    ).all()

    per_doc: dict[uuid.UUID, dict[uuid.UUID, int]] = defaultdict(lambda: defaultdict(int))
    meta: dict[uuid.UUID, tuple[str, str]] = {}
    seen_chunk_entity: set[tuple[uuid.UUID, uuid.UUID]] = set()
    for doc_id, title, doc_type, entity_id, chunk_id in rows:
        key = (chunk_id, entity_id)
        if key in seen_chunk_entity:
            continue
        seen_chunk_entity.add(key)
        per_doc[doc_id][entity_id] += 1
        meta[doc_id] = (title, str(doc_type))
    return per_doc, meta


async def related(
    session: AsyncSession, user: User, document_id: uuid.UUID, *, limit: int = 20
) -> list[RelatedDocument]:
    """Documents liés à `document_id`, triés par force (FR-006).

    Score = Σ min(mentions_a, mentions_b) par entité partagée + bonus version
    (autre version du même document) + bonus co-mentions (nb d'entités partagées).
    Chaque lien porte ses `reasons`. Filtré aux collections du user (R1).
    """
    per_doc, meta = await _entities_per_document(session, user)
    if document_id not in per_doc:
        return []

    source_entities = per_doc[document_id]

    # Versions du même document logique : ici l'identité document = documents.id,
    # les versions vivent SOUS un document (document_versions). Le "lien de version"
    # au sens 004 = documents partageant un `content_hash` d'historique commun.
    # Le modèle relie versions au même Document ; deux Documents distincts issus de
    # la même source/path ne sont pas fusionnés → on détecte le lien de version par
    # graph_edges relation "versions" si présent, sinon on l'omet (jamais d'erreur).
    version_links = await _version_linked_documents(session, document_id)

    results: list[RelatedDocument] = []
    for other_id, other_entities in per_doc.items():
        if other_id == document_id:
            continue
        shared = set(source_entities) & set(other_entities)
        reasons: list[RelatedReason] = []
        strength = 0.0

        if shared:
            weighted = sum(
                min(source_entities[e], other_entities[e]) for e in shared
            )
            strength += float(weighted)
            reasons.append(
                RelatedReason(
                    type="shared_entities",
                    detail=f"{len(shared)} entité(s) partagée(s) (poids {weighted})",
                )
            )
            # Co-mentions : bonus léger proportionnel au nb d'entités partagées.
            strength += 0.5 * len(shared)
            reasons.append(
                RelatedReason(
                    type="co_mention",
                    detail=f"{len(shared)} entité(s) co-mentionnée(s)",
                )
            )

        if other_id in version_links:
            strength += 5.0
            reasons.append(
                RelatedReason(type="version", detail="lien de version")
            )

        if strength <= 0.0:
            continue
        title, doc_type = meta.get(other_id, ("", "text"))
        results.append(
            RelatedDocument(
                document_id=other_id, title=title, doc_type=doc_type,
                strength=round(strength, 3), reasons=reasons,
            )
        )

    results.sort(key=lambda r: (-r.strength, r.title))
    return results[:limit]


async def _version_linked_documents(
    session: AsyncSession, document_id: uuid.UUID
) -> set[uuid.UUID]:
    """Documents reliés par une arête `versions` (document↔document) si le graphe
    en porte. Robuste à l'absence de telles arêtes (retourne set vide)."""
    from helixrag_core.models.entity import GraphEdge

    rows = await session.execute(
        select(GraphEdge.src_id, GraphEdge.dst_id).where(
            GraphEdge.relation == "versions",
            GraphEdge.src_kind == "document",
            GraphEdge.dst_kind == "document",
            (GraphEdge.src_id == document_id) | (GraphEdge.dst_id == document_id),
        )
    )
    linked: set[uuid.UUID] = set()
    for src, dst in rows.all():
        linked.add(dst if src == document_id else src)
    return linked
