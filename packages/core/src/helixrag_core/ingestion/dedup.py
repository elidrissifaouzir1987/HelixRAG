"""Déduplication near-dup intra-collection (T032, FR-008).

Deux niveaux de dédup dans 002 :

- **Exacte** (déjà en place dans `pipeline.py`) : `documents.content_hash` (SHA-256).
  Un contenu strictement identique → un seul document canonique, localisations
  multiples.
- **Near-dup** (ce module) : deux passages de similarité cosinus ≥ seuil dans la
  MÊME collection. Le nouveau chunk est tout de même stocké mais marqué
  `Chunk.duplicate_of` → exclu du service (la route `list_chunks` filtre déjà
  `duplicate_of IS NULL`).

Portabilité SQLite (constitution IV / plan R2) : sur Postgres, 003 remplacera ce
lookup par une requête pgvector (`<=>` + index HNSW). Ici on charge les vecteurs des
chunks servis de la collection et on calcule le cosinus en Python. Coût O(n_new x
n_existing) — acceptable au labo (< 50 k documents, ingestion par lots), à basculer
sur pgvector en 003.
"""

from __future__ import annotations

import math
import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.ingestion.chunker import ChunkDraft
from helixrag_core.models.collection import Collection
from helixrag_core.models.document import (
    Chunk,
    Document,
    DocumentLocation,
    DocumentStatus,
    DocumentVersion,
)
from helixrag_core.models.source import Source

DEFAULT_THRESHOLD = 0.97


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosinus entre deux vecteurs ; 0.0 si l'un est nul ou de dimension différente."""
    if len(a) != len(b):
        return 0.0
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b, strict=True):
        dot += x * y
        na += x * x
        nb += y * y
    denom = math.sqrt(na) * math.sqrt(nb)
    if denom == 0.0:
        return 0.0
    return dot / denom


async def _served_chunk_vectors(
    session: AsyncSession, collection_id: uuid.UUID
) -> list[tuple[uuid.UUID, list[float]]]:
    """Vecteurs des chunks SERVIS de la collection (référents de dédup).

    Jointure chunks → versions(is_current) → documents(active) → locations →
    sources(collection_id), en excluant les chunks déjà marqués `duplicate_of`
    (un doublon ne peut pas être le référent d'un autre).
    """
    stmt = (
        select(Chunk.id, Chunk.embedding)
        .join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
        .join(Document, DocumentVersion.document_id == Document.id)
        .join(DocumentLocation, DocumentLocation.document_id == Document.id)
        .join(Source, DocumentLocation.source_id == Source.id)
        .join(Collection, Source.collection_id == Collection.id)
        .where(
            Collection.id == collection_id,
            DocumentVersion.is_current.is_(True),
            Document.status == DocumentStatus.ACTIVE,
            Chunk.duplicate_of.is_(None),
            Chunk.embedding.is_not(None),
        )
        .distinct()
    )
    rows = await session.execute(stmt)
    result: list[tuple[uuid.UUID, list[float]]] = []
    for chunk_id, embedding in rows.all():
        if embedding is not None:
            result.append((chunk_id, list(embedding)))
    return result


async def find_near_duplicates(
    session: AsyncSession,
    *,
    collection_id: uuid.UUID,
    drafts_with_vectors: Sequence[tuple[ChunkDraft, list[float]]],
    threshold: float = DEFAULT_THRESHOLD,
) -> dict[int, uuid.UUID]:
    """Mappe l'index d'un nouveau chunk → id d'un chunk servi quasi identique.

    Pour chaque nouveau chunk (par index), cherche dans la MÊME collection un chunk
    servi de similarité cosinus ≥ `threshold`. Le premier meilleur candidat gagne.
    Un index absent du mapping = pas de near-dup.

    Note portabilité : lookup Python (SQLite-friendly). pgvector en 003.
    """
    if not drafts_with_vectors:
        return {}

    existing = await _served_chunk_vectors(session, collection_id)
    if not existing:
        return {}

    mapping: dict[int, uuid.UUID] = {}
    for index, (_draft, vector) in enumerate(drafts_with_vectors):
        best_id: uuid.UUID | None = None
        best_sim = threshold
        for chunk_id, ref in existing:
            sim = _cosine(vector, ref)
            if sim >= best_sim:
                best_sim = sim
                best_id = chunk_id
        if best_id is not None:
            mapping[index] = best_id
    return mapping
