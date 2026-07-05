# Tasks: Corrélation par graphe de connaissances

**Input**: specs/004-graphe/ (spec, plan avec research intégrée, contracts/api.md)
**Tests**: TDD sur projection/permissions (entité partagée), corrélations, verdicts.

## Phase 1 : Foundational

- [x] T001 Migration 0004 : table `contradiction_verdicts` (chunk_a/chunk_b normalisés + unique, verdict bool, justification str(500), model_id, created_at) vérifiée `--sql` + modèle models/graph.py ; Settings += graph_max_nodes=400, deep_search_max_steps=6
- [x] T002 graph/projection.py : sous-graphe autorisé DÉRIVÉ des chunks accessibles (R1 — jointure chunk_entities→chunks→versions(is_current)→locations→sources→collections ∩ user ; admin tout) : nœuds entités+documents, degré et arêtes recalculés sur le sous-ensemble, filtres kind/collection/q, plafond top-degré + truncated + tests TDD (SC-005 : entité partagée entre A et B, member A ne voit que les mentions/arêtes de A)
- [x] T003 [P] graph/heuristics.py : extraction locale sans LLM (noms propres récurrents ≥2 occurrences, bigrammes capitalisés, stopwords FR/EN, type OTHER) + tests

## Phase 2 : US2 — Corrélations (backend d'abord : l'écran s'y branche)

- [x] T004 graph/correlations.py : timeline (dates meta source avec repli ingestion, groupé par document, ordonné), entity_map (1-2 sauts pondérés), related (entités partagées pondérées + version + co-mentions, avec reasons) — SQL portable + tests TDD (fixtures de graphe dédiées)
- [x] T005 graph/contradictions.py : candidats cosinus ∈ [0,75;0,97] inter-documents même collection (embeddings déjà en base), jugement LLM JSON strict (pattern enricher FR-014), verdicts positifs ET négatifs mémorisés (idempotence), arête contredit ; sans modèle → LLMRequiredError 409 + tests FakeLLM (SC-002 : contradiction plantée détectée, paire compatible refusée, rejugement évité)
- [x] T006 routers/graph.py conforme à contracts/api.md (GET /graph, /graph/entities/{id} +timeline+map, /documents/{id}/related, POST contradictions, POST /graph/extract admin+verrou) + tests routes/permissions
- [x] T007 graph/extraction.py : job `entities_extract` (réutilise JobQueue/IngestJob type dédié ; marqueur extracted_meta.entities_enriched ; LLM configuré → enricher existant, sinon heuristics ; idempotent) + tests (FR-010, SC-006 relance = 0 retraitement)

## Phase 3 : US1 — Écran Graphe

- [x] T008 [P] UI GraphPage (/graph, sidebar activée — dernier « à venir » supprimé) : react-force-graph-2d (import dynamique), nœuds colorés par kind (tokens design system) taille=degré, documents en forme distincte, arêtes typées, zoom/pan, filtres (kind, collection, recherche debounce), bandeau truncated, empty state « lancer l'extraction » (CTA admin → POST /graph/extract) + panneau latéral nœud (détails, mentions ancrées cliquables → Bibliothèque, documents liés, boutons Chronologie/Carte/« Poser une question » → /chat pré-rempli) + vues Chronologie (liste datée) et Contradictions (paires côte à côte) + tests vitest (force-graph mocké)
- [x] T009 [US1] Vérification live : SC-001 (filtres), SC-003 (chronologie ≥3 docs corpus démo), SC-007 (plafond fluide)

## Phase 4 : US3 — Recherche approfondie

- [x] T010 chat/deep_search.py : boucle pilotée code (R3 — le modèle choisit l'outil via JSON contraint {search|timeline|entity_map|related|finish}, exécution serveur, plafond, contexte accumulé dédupliqué) → synthèse via le flux cité 003 + bibliographie ; événements plan_step (R4) ; plan persisté dans la trace ; interruption/erreur d'étape propre + tests FakeLLM (plan ≥2 étapes, plafond, étape vide assumée)
- [x] T011 Route : `deep_search: true` sur POST messages (refusé en duel) + UI ChatPage : toggle « Recherche approfondie », rendu du plan (étapes avec état, spinner/coche), bibliographie = panneau sources final + tests vitest (flux plan_step synthétique)
- [x] T012 [US3] Vérification live : SC-004 (question transverse, plan visible, biblio ≥3 sources, <2 min local)

## Phase 5 : US4 + Polish

- [x] T013 Vérification live extraction : corpus sans entités → heuristique locale → graphe peuplé → relance idempotente ; puis avec LLM (Ollama/Claude) → types fiables (SC-006) ; SC-002 contradictions live (planter 2 docs contradictoires dans le corpus démo)
- [x] T014 /speckit-analyze + corrections + rapport-final.md ; éval RAG non régressée ; a11y GraphPage (navigation clavier du panneau, alternative liste du graphe pour lecteurs d'écran)
- [x] T015 Merge FF 004-graphe → main

## Dependencies & Parallel

T001→T002→(T004∥T005∥T003)→T006→T007 ; T008 démarre dès le contrat (mock API) en
parallèle du backend ; T010-T011 après T004-T006. Agents : backend graphe (T001-T007),
UI graphe (T008), deep search (T010-T011) — périmètres disjoints (deep_search touche
chat/* et ChatPage : à séquencer avec l'agent UI graphe s'il touche ChatPage — NON :
T008 ne touche pas ChatPage, T011 oui → l'agent deep search prend T011 UI).

## Implementation Strategy

MVP = T001-T009 (graphe visible + corrélations). Les SC live jalonnent chaque phase.
