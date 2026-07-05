# Tasks: Administration, onboarding & packaging final

**Input**: specs/006-admin-packaging/ (spec, plan R1-R6, contracts/api.md)

## Phase 1 : US1 — Admin & quotas

- [x] T001 Migration 0006 (users.monthly_cost_quota_usd float nullable) + services/analytics_service.py (agrégats R1 : volumes, coûts mois/total par provider/modèle, no_source_rate_30d — messages assistants au texte « aucune source » fixe —, top documents cités, questions récentes, consommation par user) + services/quota_service.py (quota effectif, consommation mois, garde R2) + tests TDD (chiffres exacts vs fixtures, quota : bloqué payant/libre local/duel 402/relevé → débloqué, base vide → zéros)
- [x] T002 Routes admin_stats.py conformes au contrat + garde 402 dans messages/duel/regenerate + tests RBAC/402
- [x] T003 [P] UI AdminPage (/admin, entrée sidebar Administration) : cartes volumes/coûts/santé, barres SVG coût par modèle, tables top-docs/questions/users avec édition quota inline + quota global ; code erreur quota_exceeded → message chat dédié + tests vitest
- [x] T004 [US1] Live : SC-001 (croisement SQL ≥5 indicateurs), SC-002 (quota 0,001 $ → Claude 402 / Ollama OK)

## Phase 2 : US2 — Onboarding & démo

- [x] T005 seed/generate_demo.py (corpus synthétique versionné ≥12 fichiers/≥5 familles, cohérent avec eval/dataset.jsonl) + POST /demo/seed (admin, génération serveur → uploads via pipeline, idempotent) + tests
- [x] T006 [P] UI Onboarding : détection corpus vide, 3 étapes avec états (démo en un clic admin / message adapté member, progression via file, première question pré-remplie), dismiss localStorage, jamais bloquant + tests vitest
- [x] T007 [US2] Live : SC-003 (base vierge → réponse citée ≤5 min chrono via démo), SC-004 (éval RAG sur le corpus démo)

## Phase 3 : US3 — Docs & déploiement

- [x] T008 [P] Docs : README final (présentation, capacités honnêtes, install native+compose vérifiées, dépannage, placeholders captures listés), docs/installation.md, docs/administration.md, docs/connecteurs.md (squelette compilable + test d'import), docs/architecture.md rafraîchi (état final réel)
- [x] T009 [P] infra/k8s/*.yaml commentés (namespace, secrets exemple, api/web/workers/ml, pg+redis, services, ingress exemple) + validation à sec (R5)
- [x] T010 [US3] Vérification : chaque commande des guides exécutée telle quelle ; k8s dry-run/parse OK

## Phase 4 : US4 — Passes qualité & clôture

- [x] T011 (revue 3 agents, 7 correctifs `22216fc`) /code-review (medium) sur le delta 004→006 → corrections des défauts confirmés
- [x] T012 (AdminPage inspectée live + interactions quota prouvées, correctifs UI dans `22216fc`) Audit UI transverse (grille impeccable) écran par écran → corrections
- [x] T013 /speckit-analyze + rapport-final.md (feature) + **rapport-projet.md** (6 phases, preuves live, suite chronométrée SC-007, limites/backlog)
- [ ] T014 Merge FF 006-admin-packaging → main — PROJET LIVRÉ

## Agents

A = backend (T001-T002, T005 backend) ; B = frontend (T003, T006) ; C = docs+k8s
(T008-T009). Périmètres disjoints. T004/T007/T010-T014 = intégration (moi).
