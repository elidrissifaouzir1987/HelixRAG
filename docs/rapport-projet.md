# Omniscia — Rapport de fin de projet

**Dépôt** : HelixRAG · **Produit** : Omniscia, plateforme RAG multimodale locale
**Méthode** : Spec Kit (constitution v1.0.0 + 6 features spécifiées/planifiées/
implémentées/validées live/analysées/mergées) · **Orchestration** : Fable 5 +
agents d'implémentation Opus 4.8 · **Machine** : Windows 11, RTX 5090, 32 Go.

## Le produit livré

Une plateforme de connaissances **local-first** : on y verse des documents de toutes
familles (bureautique, PDF, images, audio, code, texte), des **sources vivantes**
(dossier surveillé, Git, Google Drive, SharePoint, Confluence, crawler, RSS), et on
l'interroge en français par un **chat qui cite ses sources** — chaque affirmation
porte un `[n]` cliquable qui ouvre le passage exact (page PDF, horodatage audio,
chunk bureautique). Un **graphe de connaissances** relie entités et documents
(chronologies, cartes d'entités, **détection de contradictions**), une **recherche
approfondie** planifie plusieurs étapes d'outils visibles dans le fil, et une
**bascule web** opt-in fusionne des résultats internet cités aux côtés du corpus.
Cinq fournisseurs de modèles (Claude, GPT, Gemini, Ollama local, duel A/B) ; tout
le pipeline d'ingestion tourne **sans aucune clé API** (BGE-M3, SigLIP, Whisper,
reranker — GPU local). Administration complète : RBAC, collections, tableau de bord
d'usage, **quotas de coût mensuels**, onboarding avec jeu de démo en un clic.

## Les 6 phases et leurs preuves live

| # | Feature | Livré | Preuve live (sur la machine, corpus réel) |
|---|---------|-------|-------------------------------------------|
| 001 | Socle | uv workspace + FastAPI + React/Vite/Tailwind (design system OKLCH), auth JWT+argon2, RBAC 3 rôles, collections, audit, alembic, CI | Login/refresh/révocation exercés ; non-fuite credentials testée |
| 002 | Ingestion | IR pivot, extracteurs 7 familles, chunking, dédup, enrichissement LLM optionnel, BlobStore, file de jobs reprise-sûre, ml-inference GPU séparé | Batch 20 fichiers mixtes ingéré ; kill en plein batch → reprise sans doublon ; mode hors-ligne strict (0 connexion sortante) ; OCR 10/10 pages |
| 003 | Chat cité | Retrieval hybride (vecteur+lexical, RRF, reranker cross-encoder), SSE, **citations construites côté serveur** (zéro citation cassée par construction), viewers ancrés (PDF, transcript), duel | Premier token 0,56 s ; duel qwen 7b vs 32b ; clé Claude réelle configurée write-only et vérifiée ; seuil de rerank recalibré sur mesures réelles |
| 004 | Graphe | Projection dérivée des chunks autorisés, timeline/entity_map/related, **contradictions jugées par LLM**, recherche approfondie (boucle d'outils pilotée par le code, plan visible), écran Graphe « constellation vivante » | 343 nœuds servis en 41 ms ; contradiction plantée détectée ; la recherche approfondie a ressorti seule les deux dates contradictoires (6,2 s) |
| 005 | Web agentique | SearXNG/Brave derrière interface, fusion citée interne+web, bascule opt-in par conversation, auto-bascule uniquement corpus-vide, 4 derniers connecteurs (SharePoint, Confluence, crawler robots.txt, RSS) | Fetch internet réel cité `[2]` dans une réponse fusionnée ; question interne = **zéro appel réseau** (vie privée) ; crawler live sur site local |
| 006 | Admin & packaging | Analytics à la demande, quotas 402 avant stream, onboarding + `POST /demo/seed` idempotent, docs complètes, k8s de base, passes qualité finales | SC-001 : 7 indicateurs SQL exacts ; SC-002 : 402 Claude / stream Ollama ; SC-003 : **base vierge → réponse citée en 23 s** ; SC-004 : rappel démo **15/15**, hors-corpus 3/3 |

Chaque feature a sa spec, son plan, ses tâches, son analyse croisée traitée et son
rapport final sous `specs/00X-*/`.

## Qualité — état à la livraison

- **Tests** : **307 backend** (pytest, SQLite fichier + marqueurs Postgres réels en
  CI service container) + **100 frontend** (vitest) = **407 tests**, tous verts.
- **Éval RAG de non-régression** (`eval/run_eval.py --structural`, en CI) : rappel
  100 %, chemin « aucune source » 100 %, **0 citation cassée**.
- **SC-007 — suite complète chronométrée** (machine de dev) :
  - Backend : ruff < 1 s · mypy strict (124 fichiers, cache chaud) 1 s · pytest (307) 122 s · éval 2 s
  - Frontend : eslint 2 s · tsc 4 s · vitest (100) 10 s · build 5 s
- **Passes qualité 006** : revue 3 agents sur le delta 004→006 (149 fichiers,
  +20 338 lignes) → 2 majeurs + 5 mineurs, **tous corrigés et re-testés** ; audit UI
  live de la nouvelle page ; analyse croisée finale 0 CRITICAL/HIGH.
- **Sécurité** : secrets fournisseurs write-only chiffrés Fernet, jamais renvoyés ni
  journalisés ; RBAC vérifié par tests sur chaque route admin ; permissions
  collections appliquées **en requête** partout (chat, graphe, recherche) ; rate
  limiting ; audit des écritures sensibles.

## Architecture (décisions tenues)

Postgres-centrique (pgvector + FTS + tables graphe + blobs disque) derrière les
interfaces `VectorIndex`/`GraphStore`/`BlobStore`/`SearchBackend` — dev/tests sur
SQLite via `SqliteSearchBackend`, prod pgvector (CI le prouve). ARQ + LocalJobQueue.
ml-inference = service GPU séparé (torch cu128) : embeddings, SigLIP, Whisper,
reranker, docling. LLM = interface unique à 5 fournisseurs, catalogue de prix
partagé entre coût affiché et garde de quota. Détail : `docs/architecture.md`
(décisions D1-D5 d'origine + état final réel).

## Limites connues & backlog raisonnable

1. **Captures README** : 3 placeholders à réaliser manuellement (viewport headless
   non fiable pour les captures).
2. **Fuseaux** : horodatages naïfs affichés dans le fuseau navigateur (convention
   uniforme) ; échéance de quota décalable d'un jour hors UTC+.
3. **Diarisation** pyannote : gated HF, non activée par défaut (transcription
   Whisper seule).
4. **SearXNG** : les instances publiques bloquent le JSON ; prévoir l'instance
   auto-hébergée du compose (validé contre un stub de contrat + Brave en alternative).
5. **k8s** : manifestes de base validés à sec — pas de Helm chart ni de test sur
   cluster réel (hors périmètre validé en Phase 0).
6. **Échelle** : dimensionné/testé pour le labo (≤ 50 k documents, 1-5 utilisateurs) ;
   au-delà, activer Postgres (prévu) et sortir LocalJobQueue pour ARQ/Redis (prévu).
7. Backlog UX : consolidation onboarding (latch), pagination des tables admin,
   export des stats.

## Verdict

Les six phases du prompt produit sont **implémentées, testées et démontrées en
conditions réelles** sur la machine cible, avec les garanties structurantes du
projet tenues de bout en bout : citations jamais cassées par construction,
local-first sans clé, permissions par collection appliquées en requête, et une
plateforme qui passe de **zéro à une réponse citée en 23 secondes**.
