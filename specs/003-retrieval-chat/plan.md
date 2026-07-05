# Implementation Plan: Recherche & chat multi-modèle

**Branch**: `003-retrieval-chat` | **Date**: 2026-07-05 | **Spec**: [spec.md](spec.md)

## Summary

Livrer la boucle produit complète : retrieval hybride (vecteur + lexical + graphe,
fusion RRF, rerank cross-encoder GPU) derrière une interface `SearchBackend` à deux
implémentations (SQLite dev-natif / Postgres pgvector+FTS en CI et compose), citations
construites côté serveur et résolubles, routeur LLM 5 providers (local-first Ollama),
chat SSE persistant scopé aux collections, viewer ancré (PDF/transcript/code), mode
duel, éval RAG de non-régression.

## Technical Context

**Language/Version**: Python 3.13 (workspace) + TS/React ; ml-inference : +`/rerank`
(BGE-reranker-v2-m3)

**Primary Dependencies**: nouveaux — sse-starlette (SSE), anthropic, openai,
google-genai (providers, importés paresseusement), pdfjs-dist + react-markdown +
shiki + katex (front). Réutilisés : MLClient, EmbeddingVector, graph_edges, Fernet.

**Storage**: `SearchBackend` (interface, constitution IV) : `SqliteSearchBackend`
(cosinus Python + lexical LIKE/tokens — dev natif sans Docker, corpus labo) et
`PostgresSearchBackend` (pgvector HNSW + tsvector/ts_rank + RRF SQL). Nouvelles tables
conversations/messages/citations/llm_credentials/answer_traces (migration 0003).

**Testing**: pytest SQLite (pipeline complet avec SqliteSearchBackend + FakeLLM
streaming) ; job CI Postgres (service container pgvector/pgvector:pg17) exécutant les
tests marqués `@pytest.mark.postgres` (PostgresSearchBackend réel) ; éval RAG
(`eval/run_eval.py`, ≥15 QA sur corpus démo) locale + live ; vitest.

**Target Platform**: dev natif Windows (SQLite + Ollama + ml-inference GPU) ; compose
= Postgres réel.

**Project Type**: web + service ML.

**Performance Goals**: recherche < 2 s (SC-003) ; premier token < 5 s local ; rerank
top-40 en un appel GPU.

**Constraints**: citations serveur uniquement (FR-014) ; réponse sans source explicite
(FR-002) ; scope collections STRICT en requête (SC-005) ; clés Fernet write-only.

**Scale/Scope**: corpus labo (≤ ~100 k chunks pour le backend SQLite, documenté) ;
~14 endpoints + SSE ; écran Chat 3 zones + viewer + réglages providers.

## Constitution Check

| Principe | Impact 003 | Statut |
|---|---|---|
| I. Local-first | Parcours complet Ollama sans clé (SC-004, US1) ; providers cloud opt-in | ✅ |
| II. Citations | Cœur de la feature : citations serveur, traces admin (FR-015), zéro citation cassée (SC-001) | ✅ |
| III. Contenu = donnée | Passages en blocs de données dans les prompts ; citations construites hors LLM (FR-014) | ✅ |
| IV. Interfaces | `SearchBackend` (SQLite/Postgres), `LLMProvider` étendu (5 impls), MLClient +/rerank | ✅ |
| V. Plugins | Providers LLM enregistrés par registre extensible | ✅ |
| VI. Permissions | Scope conversation ∩ collections user appliqué DANS les requêtes + tests (SC-005) | ✅ |
| VII. Qualité | Éval RAG de non-régression dès 003 (FR-016/SC-001), TDD retrieval (RRF, fusion, seuils) | ✅ |

Aucune violation.

## Project Structure

### Documentation (this feature)

```text
specs/003-retrieval-chat/
├── spec.md  plan.md  research.md  data-model.md  quickstart.md  tasks.md
└── contracts/{api.md, sse.md, ml-rerank.md}
```

### Source Code (repository root)

```text
packages/core/src/helixrag_core/
├── retrieval/
│   ├── backend.py              # SearchBackend (interface) + résultats typés
│   ├── sqlite_backend.py       # cosinus Python + lexical tokens (dev/tests)
│   ├── postgres_backend.py     # pgvector HNSW + tsvector + RRF SQL (CI/compose)
│   ├── fusion.py               # RRF, expansion graphe (voisins entités 1-2 sauts)
│   ├── rerank.py               # via MLClient /rerank ; seuil de confiance
│   └── service.py              # retrieve(query, user, scope) → passages scorés
├── llm/
│   ├── provider.py             # (002) étendu : stream_chat, count/cost, vision?
│   ├── providers/              # anthropic.py, openai_compat.py, gemini.py, ollama.py
│   ├── catalog.py              # catalogue modèles (coût/vitesse/qualité) + dispo
│   └── credentials.py          # stockage Fernet write-only + test de connexion
├── chat/
│   ├── service.py              # orchestration : retrieve → prompt cité → stream
│   ├── prompts.py              # prompts système FIXES (citations [n], sans-source)
│   ├── citations.py            # résolution [n]→chunk, extraits, construction serveur
│   └── titles.py               # titre auto + suggestions de suivi
└── models/chat.py              # Conversation, Message, Citation, LLMCredential, AnswerTrace

apps/api : routers/{chat.py (SSE), conversations.py, search.py, providers.py, viewer.py}
apps/api/alembic/versions/0003_chat.py
apps/ml-inference : +/rerank (BGE-reranker-v2-m3)
apps/web/src/pages/ChatPage.tsx (3 zones) + viewer/ (PdfViewer, TranscriptViewer,
TextAnchorViewer) + SettingsProviders (admin) + duel
eval/ : dataset.jsonl (≥15 QA) + run_eval.py (rappel sources, citations résolues)
```

**Structure Decision**: le retrieval vit dans core (testable), le chat orchestré dans
core/chat (l'API ne fait que SSE + auth). Le viewer sert le blob via un endpoint
dédié avec contrôle de permissions (jamais de chemin disque exposé).

## Complexity Tracking

Aucune violation — section vide.
