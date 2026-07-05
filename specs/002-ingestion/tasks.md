# Tasks: Ingestion multimodale

**Input**: specs/002-ingestion/ (spec, plan, research, data-model, contracts, quickstart)
**Tests**: TDD sur chunker, dédup, pipeline (tout-ou-rien), filtrage permissions.

## Phase 1 : Setup

- [ ] T001 Dépendances : ajouter à packages/core tree-sitter(+language-pack), GitPython, google-api-python-client+auth, watchfiles, pgvector, lingua-language-detector, cryptography ; docling va dans ml-inference (R10) ; `uv sync` passe et reste léger (torch exclu)
- [ ] T002 [P] Scaffold apps/ml-inference : projet uv séparé (torch cu128 index PyTorch, faster-whisper, sentence-transformers, transformers, pyannote.audio optionnel), FastAPI /health, README d'installation (quickstart §Prérequis)
- [ ] T003 [P] Fixtures synthétiques apps/api/tests/fixtures/ : générateur `make_fixtures.py` (pdf natif, pdf scanné, docx avec tableau+titres, pptx avec notes, xlsx, md, txt, png avec texte, wav 2 voix synthétiques, mp4 court, mini dépôt git) + fichiers committés petits

## Phase 2 : Foundational

- [ ] T004 packages/core/src/helixrag_core/ir.py : DocumentIR + Blocks pydantic (Heading, Paragraph, Table, CodeBlock, ImageBlock, TranscriptSegment, PageBreak ; page/section_path/timecode) + tests de sérialisation
- [ ] T005 [P] stores/blob.py : interface BlobStore + LocalDiskBlobStore (clé sha256, écriture atomique) + tests
- [ ] T006 [P] stores/vector.py : TypeDecorators EmbeddingVector(1024) (pgvector↔JSON) et SearchText (TSVECTOR↔TEXT) (R2) + tests des deux dialectes (compilation)
- [ ] T007 models/{document,entity,source}.py conformes à data-model.md + migration alembic 0002 (avec trigger tsvector Postgres) vérifiée `--sql`
- [ ] T008 jobs/queue.py : interface JobQueue + LocalJobQueue (asyncio, concurrence bornée, reprise au démarrage : running→pending ré-enfilés, SC-009) + tests ; jobs/arq_queue.py ArqJobQueue (compose) + apps/workers/tasks.py
- [ ] T009 ml/schemas.py + ml/client.py : MLClient httpx (contrat ml-inference.md, retries, batch ≤128) + FakeMLClient déterministe + tests
- [ ] T010 Config : nouvelles Settings (ml_inference_url, blob_dir, max_upload_mb=500, fernet_key pour credentials sources, ingest_concurrency) + .env.example mis à jour

## Phase 3 : US1 — Déposer des documents bureautiques (P1) 🎯 MVP

- [ ] T011 [P] [US1] Tests TDD chunker dans apps/api/tests/unit/test_chunker.py : frontières de sections, cible 300-800 tokens (R9), overlap 15 %, tableau jamais coupé, code jamais coupé, section_path préfixé, page conservée
- [ ] T012 [US1] ingestion/chunker.py — tests T011 verts
- [ ] T013 [P] [US1] Extracteurs : base.py (registre par mime/extension) + text.py (md structure titres, txt) + office.py (docling : PDF natif/scanné OCR fallback par seuil de densité, DOCX, PPTX notes, XLSX ; tableaux → Block Table) + tests sur fixtures T003
- [ ] T014 [US1] ingestion/indexer.py : persistance transactionnelle version+chunks+tsv+embedding (via MLClient) ; bascule is_current en fin ; tests tout-ou-rien (échec simulé au milieu → zéro ligne)
- [ ] T015 [US1] ingestion/pipeline.py : fetch→extract→chunk→index avec mise à jour stage/progress du job, erreurs propres par document (FR-002/SC-008) + tests avec FakeMLClient
- [ ] T016 [US1] connectors/base.py (protocole + registre entry points) + connectors/upload.py ; routes uploads.py (multipart, 413/415, viewer→403) + ingest_jobs.py (liste filtrée collections + retry) + tests RBAC/permissions (SC-007 file)
- [ ] T017 [US1] routes documents.py (liste filtres + détail + chunks paginés, filtrage collections en requête) + tests SC-007 Bibliothèque
- [ ] T018 [P] [US1] UI LibraryPage (filtres, liste, états, skeletons, empty state) + DocumentDetailPage (métadonnées, versions, localisations, chunks avec ancrage) + FileIngestion intégrée à ConnectorsPage (polling 2 s) + tests vitest
- [ ] T019 [US1] Vérification live : upload lot bureautique réel via UI, PDF scanné OCR (SC-003 partiel), fichier corrompu (SC-008)

**Checkpoint** : US1 démontrable — upload → ingestion → Bibliothèque.

## Phase 4 : US2 — Image, audio, vidéo (P2)

- [ ] T020 [US2] apps/ml-inference complet : /embed/text (BGE-M3), /embed/image (SigLIP 2), /transcribe (faster-whisper + pyannote optionnel R3), /ocr (RapidOCR) ; chargement paresseux, /health détaillé
- [ ] T021 [P] [US2] extractors/image.py : OCR + EXIF + embedding SigLIP (stocké comme embedding du chunk image) ; caption = enrichissement optionnel + tests fixtures
- [ ] T022 [P] [US2] extractors/audio.py : normalisation ffmpeg → /transcribe → TranscriptSegments horodatés/locuteurs ; regroupement en chunks par fenêtre temporelle + tests (FakeML)
- [ ] T023 [US2] extractors/video.py : piste audio → pipeline audio ; keyframes ffmpeg scene>0.3 (R5) → OCR + timecodes ; chunks av avec t0/t1 + tests
- [ ] T024 [US2] Validation live GPU (quickstart SC-004) : audio 2 voix réel, vidéo courte, image texte — timecodes ±2 s, locuteurs distingués

## Phase 5 : US3 — Sources vivantes (P3)

- [ ] T025 [US3] Services sources : CRUD + validation config par schéma connecteur, secrets Fernet, sync_source (verrou anti-double-run, source_runs, curseur), planification (cron LocalJobQueue/ARQ) + routes sources.py + tests
- [ ] T026 [P] [US3] connectors/folder.py : scan complet + delta mtime/taille, détection suppressions (FR-009 removed), collection cible + tests sur dossier temporaire
- [ ] T027 [P] [US3] connectors/git.py : clone superficiel + delta par diff de commits (2/200 → 2 retraités SC-006), code découpé tree-sitter (extractors/code.py fonctions/classes, README/md via office/text) + tests sur mini dépôt fixture
- [ ] T028 [US3] connectors/gdrive.py : OAuth installed-app (R8), changes.list delta, download/export Google Docs→docx ; route gdrive/authorize + tests unitaires mockés (validation live dépendante d'un compte, note au rapport)
- [ ] T029 [US3] Versions : re-ingestion d'un document modifié → version_no+1, is_current bascule, historique consultable (FR-009) + tests
- [ ] T030 [US3] UI ConnectorsPage complète : formulaire auto depuis config_schema, statut/dernière sync/volumétrie/erreurs, sync manuelle, pause, runs + tests vitest
- [ ] T031 [US3] Vérification live : dossier surveillé (ajout/modif/suppression) + dépôt git local 200 fichiers (SC-006)

## Phase 6 : US4 — Dédup & enrichissement (P4)

- [ ] T032 [P] [US4] ingestion/dedup.py : hash canonique inter-sources (document existant → nouvelle localisation seulement, SC-005) + near-dup cosinus ≥ 0,97 intra-collection (duplicate_of) + tests TDD
- [ ] T033 [US4] ingestion/enricher.py : résumé/entités/thèmes/questions via LLM configuré (provider abstrait minimal — Ollama en premier), contenu encapsulé données inertes + sortie JSON validée (FR-014), dégradé sans LLM (FR-007) ; upsert entities/chunk_entities/graph_edges (mentions, co_occurs) + tests avec FakeLLM
- [ ] T034 [US4] Vérification live : même fichier via 2 chemins (SC-005), enrichissement avec Ollama local

## Phase 7 : Polish

- [ ] T035 [P] Compose : services workers + ml-inference (GPU) + volumes modèles ; docs déploiement
- [ ] T036 [P] Audit accessibilité des 3 écrans + états d'erreur élégants
- [ ] T037 /speckit-analyze + rapport fait/reste-à-faire + verify.ps1 chronométré
- [ ] T038 Merge FF 002-ingestion → main après verte finale

## Dependencies & Parallel

Phase 1 → 2 → US1 → (US2 ∥ US3 après T016) → US4 → Polish. T020 (ml-inference réel)
peut démarrer dès T009 (contrat figé). Parallélisables : T002/T003 ; T005/T006 ;
T011/T013 ; T021/T022 ; T026/T027 ; T032 pendant US3.

## Implementation Strategy

MVP = Phases 1-3 (upload bureautique bout-en-bout avec FakeML remplacé par le service
réel dès T020). Chaque US se termine par une vérification live listée dans quickstart.
