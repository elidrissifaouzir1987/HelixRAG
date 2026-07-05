"""Fusion RRF + expansion graphe (R2).

- RRF : `score(chunk) = Σ_listes 1/(k + rang)` (k=60 par défaut), robuste sans
  calibration inter-scores (seul le rang compte).
- Expansion graphe (1 saut, poids x0,5) : les entités des top-10 chunks fusionnés
  tirent les AUTRES chunks qui les mentionnent (contexte relationnel, constitution VI
  respectée car la recherche reste scopée) ; ces candidats reçoivent un score RRF
  réduit pour ne pas dominer les hits directs.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from helixrag_core.models.document import Chunk, DocumentVersion
from helixrag_core.models.entity import ChunkEntity
from helixrag_core.retrieval.backend import SearchHit

SourceKind = str  # "vector" | "lexical" | "graph"


@dataclass(frozen=True)
class Candidate:
    chunk_id: uuid.UUID
    score: float  # score RRF fusionné
    source: SourceKind  # branche d'origine dominante (trace admin)


def reciprocal_rank_fusion(
    ranked_lists: dict[SourceKind, list[SearchHit]],
    *,
    k: int = 60,
) -> dict[uuid.UUID, tuple[float, SourceKind]]:
    """RRF sur plusieurs listes rangées. Retourne {chunk_id: (score, source dominante)}.

    La « source dominante » d'un chunk est la branche qui lui a donné sa meilleure
    contribution (meilleur rang) — utilisée uniquement pour la trace admin.
    """
    fused: dict[uuid.UUID, float] = {}
    best_source: dict[uuid.UUID, tuple[float, SourceKind]] = {}
    for source, hits in ranked_lists.items():
        for rank, hit in enumerate(hits):
            contribution = 1.0 / (k + rank)
            fused[hit.chunk_id] = fused.get(hit.chunk_id, 0.0) + contribution
            prev = best_source.get(hit.chunk_id)
            if prev is None or contribution > prev[0]:
                best_source[hit.chunk_id] = (contribution, source)
    return {cid: (score, best_source[cid][1]) for cid, score in fused.items()}


async def expand_graph_neighbors(
    session: AsyncSession,
    seed_chunk_ids: list[uuid.UUID],
    *,
    scoped_chunk_ids: set[uuid.UUID],
    exclude: set[uuid.UUID],
) -> list[uuid.UUID]:
    """Chunks (1 saut) reliés aux entités des chunks graine — restreints au scope.

    `scoped_chunk_ids` = ensemble des chunks candidats autorisés (déjà filtrés par
    collections) : l'expansion ne peut JAMAIS sortir du périmètre de l'utilisateur.
    """
    if not seed_chunk_ids:
        return []
    entity_ids = list(
        await session.scalars(
            select(ChunkEntity.entity_id).where(
                ChunkEntity.chunk_id.in_(seed_chunk_ids)
            )
        )
    )
    if not entity_ids:
        return []
    neighbor_ids = list(
        await session.scalars(
            select(ChunkEntity.chunk_id)
            .where(ChunkEntity.entity_id.in_(entity_ids))
            .distinct()
        )
    )
    return [
        cid
        for cid in neighbor_ids
        if cid in scoped_chunk_ids and cid not in exclude
    ]


async def current_version_chunk_ids(
    session: AsyncSession, chunk_ids: list[uuid.UUID]
) -> set[uuid.UUID]:
    """Sous-ensemble des `chunk_ids` appartenant à une version courante (garde-fou)."""
    if not chunk_ids:
        return set()
    rows = await session.scalars(
        select(Chunk.id)
        .join(DocumentVersion, DocumentVersion.id == Chunk.version_id)
        .where(Chunk.id.in_(chunk_ids), DocumentVersion.is_current.is_(True))
    )
    return set(rows)
