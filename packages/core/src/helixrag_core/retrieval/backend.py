"""Interface `SearchBackend` (constitution IV) + résultats typés.

Deux implémentations partagent ce contrat : `SqliteSearchBackend` (cosinus Python +
lexical par recouvrement de tokens, dev natif sans Docker) et `PostgresSearchBackend`
(pgvector `<=>` + `ts_rank_cd`, CI/compose). Le comportement fonctionnel (candidats
scopés, scores) est identique et testé sur les deux (R1).

Le SCOPE des collections est appliqué DANS la requête de chargement/recherche
(SC-005) : `vector_search`/`lexical_search` reçoivent toujours l'ensemble des
collection_ids visibles ∩ scope conversation. `None` = admin sans restriction.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class SearchHit:
    """Un passage candidat retourné par une branche de recherche (vecteur ou lexical).

    `score` est propre à la branche (cosinus ∈ [-1, 1] côté vecteur, ts_rank/overlap
    côté lexical) — non comparable entre branches : la fusion RRF n'utilise que le RANG.
    """

    chunk_id: uuid.UUID
    score: float


class SearchBackend(Protocol):
    async def vector_search(
        self,
        query_embedding: list[float],
        *,
        collection_ids: list[uuid.UUID] | None,
        limit: int,
    ) -> list[SearchHit]:
        """Top-`limit` chunks les plus proches (cosinus) du vecteur requête, scopés."""
        ...

    async def lexical_search(
        self,
        query: str,
        *,
        collection_ids: list[uuid.UUID] | None,
        limit: int,
    ) -> list[SearchHit]:
        """Top-`limit` chunks par correspondance de termes exacts, scopés."""
        ...
