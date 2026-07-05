# Implementation Plan: Corrélation par graphe de connaissances

**Branch**: `004-graphe` | **Date**: 2026-07-05 | **Spec**: [spec.md](spec.md)

## Summary

Un module `graph/` dans core : projection du sous-graphe autorisé (dérivé des CHUNKS
autorisés — jamais de la table entities seule), quatre corrélations (timeline, carte,
liés, contradictions matérialisées), extraction rétroactive d'entités (job dédié,
heuristique locale sans LLM), outils de chat + mode recherche approfondie (plan SSE),
écran Graphe force-directed WebGL.

## Technical Context

**Language/Version**: inchangé (Python 3.13, TS/React). **Nouvelles deps** : web +=
react-force-graph-2d (WebGL/canvas, léger vs 3d). Backend : AUCUNE nouvelle dep
(SQLAlchemy + heuristiques pur Python).

**Storage**: réutilise entities/chunk_entities/graph_edges (002). Migration 0004
minimale : `graph_edges.meta` porte déjà JSON — ajouter table `contradiction_verdicts`
(paire de chunks normalisée, verdict bool, justification, jugé_le, modèle) pour
mémoriser aussi les négatifs (FR-007/edge case) + marqueur d'enrichissement :
`document_versions.extracted_meta['entities_enriched']` (pas de colonne).

**Testing**: pytest SQLite (corrélations sur graphe de fixtures, permissions
entité-partagée SC-005 en TDD) ; FakeLLM pour contradictions/plan ; vitest écran
Graphe (react-force-graph mocké — canvas non testable en jsdom) ; validation live sur
corpus démo (SC-001/002/003/004/006).

**Perf**: plafond 400 nœuds (config `graph_max_nodes`), requêtes par lots, degré
calculé en SQL (GROUP BY) ; deep search plafonné `deep_search_max_steps=6`.

## Constitution Check

| Principe | Impact 004 | Statut |
|---|---|---|
| I. Local-first | Graphe/timeline/carte/liés/extraction heuristique = 100 % locaux ; contradictions = seule fonction exigeant un modèle (message clair sinon) | ✅ |
| II. Citations | Deep search cite comme 003 + bibliographie ; chaque entrée de corrélation résout vers un passage | ✅ |
| III. Contenu = donnée | Jugement de contradiction et extraction LLM : blocs de données inertes + sortie JSON validée (réutilise le pattern enricher 002) | ✅ |
| IV. Interfaces | Requêtes via GraphService (core), CTE/SQL portable SQLite/Postgres ; pas de nouveau store | ✅ |
| V. IR + connecteurs | N/A — aucun nouvel extracteur/connecteur | ✅ |
| VI. Permissions | Projection graphe DÉRIVÉE des chunks autorisés (jointure chunk_entities→chunks→versions→locations→sources→collections) — cas entité-partagée testé | ✅ |
| VII. Qualité | TDD corrélations + permissions ; éval RAG non régressée ; SC live | ✅ |

## Project Structure

```text
packages/core/src/helixrag_core/graph/
├── projection.py     # sous-graphe autorisé (nœuds+arêtes dérivés des chunks user)
├── correlations.py   # timeline, entity_map, related (SQL portable)
├── contradictions.py # candidats near-similarity inter-docs + jugement LLM + verdicts
├── extraction.py     # job entities_extract (LLM via enricher OU heuristique locale)
└── heuristics.py     # noms propres récurrents / bigrammes capitalisés (sans LLM)
packages/core/src/helixrag_core/chat/deep_search.py   # plan + outils + synthèse (SSE plan_step)
apps/api/routers/graph.py                              # /graph, /graph/entities/{id}/…, /documents/{id}/related|contradictions, /graph/extract
apps/api/alembic/versions/0004_graphe.py
apps/web/src/pages/GraphPage.tsx (+ graph/…)           # force-graph 2D, filtres, panneau nœud
apps/web — ChatPage : toggle « Recherche approfondie » + rendu du plan (événements plan_step)
```

**Décisions** (research intégrée — feature dans la continuité, pas d'inconnue lourde) :
- R1 **Projection par chunks autorisés** : node entité = présent si ≥1 chunk autorisé le
  mentionne ; degré/arêtes recalculés sur le sous-ensemble autorisé (pas les globaux).
- R2 **Contradictions** : candidats = paires de chunks (docs différents, même collection)
  à similarité cosinus ∈ [0,75 ; 0,97] (au-dessus = near-dup déjà marqué) ; jugement LLM
  JSON strict {contradictoire: bool, justification} ; verdicts (positifs ET négatifs)
  en table pour idempotence ; arête `contredit` créée si positif.
- R3 **Deep search** = boucle d'outils PILOTÉE PAR LE CODE (pas d'agent LLM libre) :
  le modèle choisit l'outil suivant via sortie JSON contrainte parmi {search, timeline,
  entity_map, related, finish}, le serveur exécute, plafond 6 étapes, synthèse = flux
  cité 003 avec contexte accumulé + bibliographie dédupliquée côté serveur.
- R4 **Événements SSE ajoutés** : `plan_step {index, label, status, tool, found}` —
  compatibles clients existants (événements inconnus ignorés).
- R5 **react-force-graph-2d** : canvas 2D suffisant et léger ; import dynamique.

## Complexity Tracking

Aucune violation — section vide.
