# Implementation Plan: Ingestion multimodale

**Branch**: `002-ingestion` | **Date**: 2026-07-05 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/002-ingestion/spec.md`

## Summary

Construire le pipeline complet source → IR → chunks → index : extracteurs par famille
(docling pour PDF/Office, faster-whisper + pyannote pour l'audio, ffmpeg + détection de
scènes pour la vidéo, OCR + SigLIP pour l'image, tree-sitter pour le code), chunking
structurel, enrichissement LLM optionnel, dédup exacte + near-dup, indexation
transactionnelle Postgres (pgvector + tsvector + entités), service `ml-inference` GPU,
workers avec file persistée, 4 connecteurs (upload, dossier surveillé, Git, Google
Drive), écrans Connecteurs/File/Bibliothèque. Tout fonctionne sans clé API.

## Technical Context

**Language/Version**: Python 3.13 (workspace) ; service `apps/ml-inference` en projet uv
**séparé** (torch cu128 + modèles ~Go, hors workspace pour garder `uv sync` léger) ;
TypeScript 5 / React (apps/web)

**Primary Dependencies**: docling (PDF/Office + OCR + tableaux — dans ml-inference,
R10), faster-whisper,
pyannote.audio (diarisation — modèles gated HF, téléchargement unique documenté, repli
sans locuteurs), sentence-transformers (BGE-M3), transformers (SigLIP 2), ffmpeg
(binaire système), tree-sitter + tree-sitter-language-pack, GitPython,
google-api-python-client (OAuth Drive), watchfiles, pgvector (python), httpx

**Storage**: PostgreSQL 17 pgvector (runtime) ; SQLite unit tests via **TypeDecorators
portables** (Vector→JSON, TSVECTOR→TEXT sur SQLite — en 002 on alimente ces index, on
ne les interroge pas) ; BlobStore disque (`data/blobs/<sha256>`) derrière interface
(constitution IV) ; Redis optionnel (R1)

**Testing**: pytest (SQLite + FakeMLClient déterministe + fixtures synthétiques
multi-formats committées) ; validation live GPU via quickstart (RTX 5090) ; vitest

**Target Platform**: dev natif Windows sans Docker ni Redis (LocalJobQueue) ; compose =
référence (workers ARQ + Redis + ml-inference GPU)

**Project Type**: web + workers + service ML

**Performance Goals**: lot de 20 fichiers mixtes sans intervention (SC-001) ; delta Git
2/200 retraités (SC-006) ; embeddings par lots (≥ 32 textes/appel)

**Constraints**: zéro clé API pour ingérer (SC-002) ; tout-ou-rien par document
(FR-005) ; file persistée survivant au redémarrage (SC-009) ; contenu = donnée inerte
(FR-014)

**Scale/Scope**: < 50 k documents / ~2 M chunks ; 3 écrans ; ~15 endpoints + 6 internes ML

## Constitution Check

| Principe | Impact 002 | Statut |
|---|---|---|
| I. Local-first sans clé API | Embeddings/OCR/transcription locaux ; caption vision = enrichissement optionnel ; OAuth Drive = identifiants de l'admin, jamais embarqués | ✅ |
| II. Réponses citées | Ancrage section/page/timecode porté par chaque chunk dès l'ingestion | ✅ |
| III. Contenu = donnée | Enrichissement : contenu en bloc de données inerte, sortie structurée validée, jamais interpolé en prompt système | ✅ |
| IV. Postgres + interfaces | Index vecteur/lexical/graphe écrits dans LA transaction du document ; `BlobStore` et `JobQueue` : interface + 2 impls (R1/R2) | ✅ |
| V. IR + connecteurs plugin | Cœur de la feature : IR pydantic unique, protocole `Connector`, entry points `helixrag.connectors` | ✅ |
| VI. Permissions collections | Document→source→collection ; Bibliothèque/file/détail filtrés en requête + tests (SC-007) | ✅ |
| VII. Qualité vérifiée | TDD chunker/dédup/IR ; fixtures synthétiques ; SC vérifiés live | ✅ |

Aucune violation.

## Project Structure

### Documentation (this feature)

```text
specs/002-ingestion/
├── spec.md  plan.md  research.md  data-model.md  quickstart.md  tasks.md
└── contracts/{api.md, ml-inference.md}
```

### Source Code (repository root)

```text
packages/core/src/helixrag_core/
├── ir.py                        # DocumentIR, Block* (pydantic) — contrat central
├── stores/
│   ├── blob.py                  # BlobStore (interface) + LocalDiskBlobStore
│   └── vector.py                # types SQLA portables : EmbeddingVector, SearchText
├── models/
│   ├── document.py              # Document, DocumentLocation, DocumentVersion, Chunk
│   ├── entity.py                # Entity, ChunkEntity, GraphEdge
│   └── source.py                # Source, SourceRun, IngestJob
├── jobs/
│   ├── queue.py                 # JobQueue (interface) + LocalJobQueue (asyncio)
│   └── arq_queue.py             # ArqJobQueue (Redis) — compose/prod
├── ml/
│   ├── client.py                # MLClient (httpx → ml-inference) + FakeMLClient
│   └── schemas.py               # payloads embed/transcribe (miroir du contrat)
├── ingestion/
│   ├── pipeline.py              # fetch→extract→chunk→enrich→index, tout-ou-rien
│   ├── chunker.py               # découpage structurel IR→chunks
│   ├── dedup.py                 # hash canonique + near-dup cosinus
│   ├── enricher.py              # enrichissement LLM optionnel (FR-007/FR-014)
│   ├── indexer.py               # persistance transactionnelle
│   └── extractors/              # base.py (registre mime), office.py (adaptateur ml-inference, R10),
│       │                        #   text.py, image.py, audio.py, video.py, code.py
└── connectors/
    ├── base.py                  # protocole Connector + registre entry points
    └── upload.py  folder.py  git.py  gdrive.py

apps/workers/src/helixrag_workers/{main.py, tasks.py}   # hôte ARQ (mode compose)
apps/ml-inference/                                      # projet uv SÉPARÉ
├── pyproject.toml               # torch cu128, faster-whisper, sentence-transformers…
└── src/helixrag_ml/main.py     # FastAPI : health, embed text/image, transcribe, ocr, extract/document
apps/api/src/helixrag_api/routers/{uploads,documents,sources,ingest_jobs}.py
apps/api/alembic/versions/0002_ingestion.py
apps/web/src/pages/{LibraryPage,DocumentDetailPage,ConnectorsPage}.tsx
apps/api/tests/{unit/…, fixtures/}
```

**Structure Decision**: le pipeline vit dans `packages/core` (testable sans HTTP ni
worker) ; `apps/workers` n'est qu'un hôte ARQ ; en dev natif la LocalJobQueue exécute
les mêmes coroutines dans le process API (R1). `ml-inference` est autonome, appelé
uniquement par HTTP (contrat `contracts/ml-inference.md`), FakeMLClient en tests.

## Complexity Tracking

Aucune violation constitutionnelle — section vide.
