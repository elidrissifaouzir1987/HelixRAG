"""`SqliteSearchBackend` — recherche dev-native sans Docker (R1).

Charge les chunks de la version courante des documents visibles (scope collections
appliqué DANS la requête, SC-005), puis :
- vecteur : similarité cosinus Python sur l'embedding BGE-M3 (1024d) ;
- lexical : recouvrement de tokens normalisés (retrouve les codes exacts « OMN-1005 »
  même quand la formulation sémantique diffère — Acceptance Scenario US1.3).

Les near-dups (`duplicate_of IS NOT NULL`) sont EXCLUS : ils ne remontent jamais comme
candidats (leur représentant canonique suffit). Suffisant et < 100 ms jusqu'à ~100 k
chunks (borne documentée).
"""

from __future__ import annotations

import math
import uuid

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.models.collection import Collection
from helixrag_core.models.document import (
    Chunk,
    Document,
    DocumentLocation,
    DocumentStatus,
    DocumentVersion,
)
from helixrag_core.models.source import Source
from helixrag_core.retrieval.backend import SearchHit


def _tokenize(text: str) -> list[str]:
    """Tokens alphanumériques minuscules (portable, langue-agnostique)."""
    return [t for t in "".join(c.lower() if c.isalnum() else " " for c in text).split() if t]


def _cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


class SqliteSearchBackend:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def _scoped_chunk_query(
        self, collection_ids: list[uuid.UUID] | None
    ) -> Select[tuple[Chunk]]:
        """Chunks de la version COURANTE des documents actifs, scopés collections.

        La jointure collections/sources/locations vit DANS la requête — jamais de
        filtrage en post-traitement (constitution VI, SC-005).
        """
        query = (
            select(Chunk)
            .join(DocumentVersion, DocumentVersion.id == Chunk.version_id)
            .join(Document, Document.id == DocumentVersion.document_id)
            .join(DocumentLocation, DocumentLocation.document_id == Document.id)
            .join(Source, Source.id == DocumentLocation.source_id)
            .join(Collection, Collection.id == Source.collection_id)
            .where(
                DocumentVersion.is_current.is_(True),
                Document.status == DocumentStatus.ACTIVE,
                Chunk.duplicate_of.is_(None),
            )
        )
        if collection_ids is not None:
            query = query.where(Source.collection_id.in_(collection_ids))
        return query.distinct()

    async def _load_scoped_chunks(
        self, collection_ids: list[uuid.UUID] | None
    ) -> list[Chunk]:
        if collection_ids is not None and len(collection_ids) == 0:
            return []  # scopé à zéro collection → aucun candidat (jamais de fuite)
        rows = await self._session.scalars(self._scoped_chunk_query(collection_ids))
        return list(rows)

    async def vector_search(
        self,
        query_embedding: list[float],
        *,
        collection_ids: list[uuid.UUID] | None,
        limit: int,
    ) -> list[SearchHit]:
        chunks = await self._load_scoped_chunks(collection_ids)
        scored: list[SearchHit] = []
        for chunk in chunks:
            if chunk.embedding is None:
                continue
            scored.append(
                SearchHit(chunk_id=chunk.id, score=_cosine(query_embedding, chunk.embedding))
            )
        scored.sort(key=lambda h: h.score, reverse=True)
        return scored[:limit]

    async def lexical_search(
        self,
        query: str,
        *,
        collection_ids: list[uuid.UUID] | None,
        limit: int,
    ) -> list[SearchHit]:
        query_tokens = set(_tokenize(query))
        if not query_tokens:
            return []
        chunks = await self._load_scoped_chunks(collection_ids)
        scored: list[SearchHit] = []
        for chunk in chunks:
            chunk_tokens = set(_tokenize(chunk.text))
            overlap = query_tokens & chunk_tokens
            if not overlap:
                continue
            # Score = fraction des termes de la requête présents dans le passage :
            # un passage contenant le code exact recherché remonte fort.
            scored.append(
                SearchHit(chunk_id=chunk.id, score=len(overlap) / len(query_tokens))
            )
        scored.sort(key=lambda h: h.score, reverse=True)
        return scored[:limit]
