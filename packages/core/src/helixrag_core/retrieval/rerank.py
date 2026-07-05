"""Rerank cross-encoder + seuil de confiance (R2).

Appelle `MLClient.rerank` (BGE-reranker-v2-m3) sur le top-N fusionné, garde les
passages au-dessus de `retrieval_min_score`, tronque à `retrieval_max_passages`.
Aucun passage au-dessus du seuil → liste vide → chemin « aucune source » (FR-002),
géré en amont par le service de chat.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from helixrag_core.ml.client import MLClientProtocol


@dataclass(frozen=True)
class RerankedPassage:
    chunk_id: uuid.UUID
    score: float


async def rerank_and_threshold(
    ml: MLClientProtocol,
    query: str,
    passages: list[tuple[uuid.UUID, str]],
    *,
    min_score: float,
    max_passages: int,
) -> list[RerankedPassage]:
    """Reranke `passages` (chunk_id, texte), filtre au seuil, tronque.

    Retourne les passages triés par score décroissant, ≥ min_score, ≤ max_passages.
    """
    if not passages:
        return []
    id_to_str = {str(cid): cid for cid, _ in passages}
    scores = await ml.rerank(query, [(str(cid), text) for cid, text in passages])
    top_score = max(scores.values(), default=0.0)
    # Double filtre : plancher absolu (sépare le hors-corpus, calibré live) ET coupe
    # relative à 5 % du meilleur score (évite de traîner du bruit quand le top est fort).
    relative_floor = top_score * 0.05
    kept = [
        RerankedPassage(chunk_id=id_to_str[sid], score=score)
        for sid, score in scores.items()
        if score >= min_score and score >= relative_floor and sid in id_to_str
    ]
    kept.sort(key=lambda p: p.score, reverse=True)
    return kept[:max_passages]
