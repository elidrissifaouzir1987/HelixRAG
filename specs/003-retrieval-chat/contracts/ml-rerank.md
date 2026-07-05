# Contrat interne — ajout /rerank au service ml-inference

| Méthode | Route | Corps | Réponse |
|---|---|---|---|
| POST | `/rerank` | `{query: str, passages: [{id: str, text: str}] (≤64)}` | `{scores: [{id, score: float}]}` — score de pertinence croisé query×passage, ordre d'entrée conservé |

Modèle : `BAAI/bge-reranker-v2-m3` (cross-encoder, GPU, chargement paresseux comme
les autres). `/health.models` gagne `reranker: bool`. Erreurs : enveloppe 001 ;
`503 model_unavailable` si chargement impossible.
