# Tasks: Recherche & chat multi-modèle

**Input**: specs/003-retrieval-chat/ (spec, plan, research, data-model, contracts, quickstart)
**Tests**: TDD sur fusion RRF, seuils, citations serveur, scope permissions.

## Phase 1 : Setup

- [x] T001 Dépendances : core += sse-starlette, anthropic, openai, google-genai (imports paresseux) ; web += pdfjs-dist, react-markdown, remark-gfm, shiki, katex ; `uv sync` + `npm install` verts
- [x] T002 [P] Migration alembic 0003 (conversations, messages, citations, llm_credentials, answer_traces conformes à data-model.md) vérifiée `--sql` + modèles models/chat.py
- [x] T003 [P] ml-inference : endpoint /rerank (BGE-reranker-v2-m3, contrat ml-rerank.md) + MLClient.rerank + FakeMLClient.rerank déterministe (score = similarité tokens) — validé live GPU

## Phase 2 : Foundational

- [x] T004 retrieval/backend.py (interface SearchBackend : vector_search/lexical_search scopés collections) + sqlite_backend.py (cosinus Python + tokens, R1) + tests TDD
- [x] T005 [P] retrieval/postgres_backend.py (pgvector + tsvector + RRF SQL) + tests `@pytest.mark.postgres` + job CI service container pgvector/pgvector:pg17 (alembic upgrade + tests marqués)
- [x] T006 retrieval/fusion.py (RRF k=60, expansion graphe 1 saut poids ×0,5) + rerank.py (MLClient, seuil retrieval_min_score=0.3 config) + service.py retrieve() → TDD complet (fusion, seuil, scope, near-dup exclus)
- [x] T007 [P] llm/credentials.py (Fernet write-only, verify) + llm/catalog.py (catalogue statique + découverte Ollama /api/tags) + providers/ (anthropic, openai_compat pour OpenAI/générique/Ollama, gemini) avec stream_chat unifié (R3) + FakeLLMProvider streaming + tests (mocks, jamais de clé réelle committée)
- [x] T008 Settings 003 (retrieval_min_score, retrieval_top_k…) + .env.example

## Phase 3 : US1 — Question → réponse citée (P1) 🎯 MVP

- [x] T009 [US1] chat/prompts.py (système FIXE : citations [n], consigne sans-source, passages en blocs de données FR-014) + chat/citations.py (construction serveur, parsing [n], was_cited — R5) + tests TDD (rank inconnu non résolu, extraits)
- [x] T010 [US1] chat/service.py : retrieve → assemblage → stream provider → événements SSE (contrat sse.md) → persistance message/citations/trace (FR-015) ; chemin « aucune source » (FR-002) ; état interrupted proprement (SC-008) + tests FakeLLM
- [x] T011 [US1] Routes : POST /search, conversations CRUD, POST /conversations/{id}/messages en SSE (sse-starlette), 409 generation_in_progress, GET /admin/traces/{message_id} (FR-015, RBAC admin) + tests (SSE consommé par httpx stream)
- [x] T012 [P] [US1] UI ChatPage 3 zones : sidebar conversations, fil (markdown riche code/tables/KaTeX, badges [n] cliquables), panneau sources rétractable temps réel ; client SSE fetch-stream ; sélecteur de modèle (GET /models) ; états vides/erreurs élégants + tests vitest
- [x] T013 [US1] Éval : eval/dataset.jsonl (≥15 QA corpus démo + 5 hors corpus) + eval/run_eval.py (rappel sources, citations résolues, mode --structural pour CI) (R8)
- [x] T014 [US1] Vérification live : parcours complet Ollama sans clé (SC-004), eval réelle (SC-001/002), chronos (SC-003)

**Checkpoint** : poser une question et obtenir une réponse citée, 100 % local.

## Phase 4 : US2 — Multi-modèle cloud (P2)

- [x] T015 [US2] Routes providers (PUT write-only, verify, delete, GET /models avec dispo) + audit des écritures + tests RBAC
- [x] T016 [P] [US2] UI Réglages → Fournisseurs (admin) : saisie masquée write-only, tester la connexion, statut ; sélecteur de modèle enrichi (groupes par provider, badges coût/vitesse/qualité, indisponibles grisés avec raison) + tests
- [x] T017 [US2] Changement de modèle en cours de conversation (PATCH + reflet immédiat) ; modèle+coût affichés par message + tests ; erreurs provider lisibles sans fuite de clé
- [x] T018 [US2] Vérification live : clé réelle fournie par l'utilisateur OU provider générique pointé sur Ollama /v1 (démontre le chemin cloud sans clé payante)

## Phase 5 : US3 — Conversations persistées (P3)

- [x] T019 [US3] Titre auto (premier échange, via modèle de la conversation, repli heuristique) + suggestions de suivi (événement SSE) + régénération (superseded_by) + tests
- [x] T020 [US3] Scope collections : PATCH scope, application stricte dans retrieve (tests SC-005 croisés scope∩permissions), scope obsolète signalé (collection supprimée)
- [x] T021 [P] [US3] UI : renommage inline, suppression avec confirmation, sélecteur de scope (mes collections), reprise d'une conversation, suggestions cliquables, bouton régénérer + tests

## Phase 6 : US4 — Viewer ancré + duel (P4)

- [x] T022 [US4] Routes viewer : blob inline sécurisé + transcript (contrat) + tests permissions (SC-005 viewer)
- [x] T023 [P] [US4] UI viewer (Office/texte/code → TextAnchorViewer) : PdfViewer (pdfjs, page + surlignage du texte du chunk), TranscriptViewer (scroll+focus timecode), TextAnchorViewer (section/ligne) ; ouverture depuis une citation, retour fluide + tests
- [x] T024 [US4] Duel : duel_model_id (deux streams entrelacés par message_id, contrat sse.md), choose (branche retenue), UI côte à côte + tests
- [x] T025 [US4] Vérification live : SC-007 (PDF page+surlignage, transcript timecode ±2 s), duel réel 2 modèles

## Phase 7 : Polish

- [x] T026 [P] Compose : variable ENRICHMENT/API keys docs ; CI job postgres vert ; a11y ChatPage/viewer (navigation clavier des citations)
- [x] T027 /speckit-analyze + corrections + rapport-final.md + verify chronométré
- [x] T028 Merge FF 003-retrieval-chat → main

## Dependencies & Parallel

Phase 1 → 2 → US1 → (US2 ∥ US3) → US4 → Polish. T003 (rerank GPU) parallèle à T004-T006
(contrat figé, FakeML en tests). T012 (UI chat) peut démarrer dès sse.md figé.
Parallélisables : T002/T003 ; T005/T007 ; T012 pendant T009-T011 ; T016/T021/T023.

## Implementation Strategy

MVP = Phases 1-3 (chat cité 100 % local). L'éval RAG (T013) devient la porte de
non-régression de toutes les features suivantes (constitution VII).
