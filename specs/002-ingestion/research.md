# Research — 002-ingestion

Les choix de modèles/outils viennent de la Phase 0 (D2). Décisions résiduelles :

## R1 — File de jobs sans Redis en dev natif

- **Decision**: interface `JobQueue` avec deux implémentations : `LocalJobQueue`
  (asyncio, exécute les coroutines d'ingestion dans le process API — dev natif et
  tests) et `ArqJobQueue` (Redis, compose/prod). La table `ingest_jobs` est la source
  de vérité : au démarrage, tout job `pending`/`running` orphelin est ré-enfilé
  (SC-009), quel que soit le backend.
- **Rationale**: la machine de dev n'a ni Docker ni Redis ; la constitution IV impose
  de toute façon l'abstraction. Les coroutines de pipeline sont identiques dans les
  deux modes — seul l'ordonnanceur change.
- **Alternatives considered**: Memurai/WSL Redis (dépendance d'installation évitable),
  exécution synchrone dans la requête (bloque l'API, tue la progression).

## R2 — Types vecteur/lexical portables SQLite

- **Decision**: `EmbeddingVector(dim)` TypeDecorator → `pgvector.Vector` sur Postgres,
  JSON sur SQLite ; `SearchText` → colonne `TSVECTOR` maintenue par trigger sur
  Postgres (migration 0002), TEXT simple sur SQLite. Les tests unitaires vérifient
  l'ALIMENTATION des index ; leur interrogation (003) sera testée sur Postgres en CI
  (service container) et en live.
- **Rationale**: contrainte « tests natifs sans Docker » (001/R4) maintenue malgré
  pgvector.

## R3 — Diarisation pyannote (modèles gated)

- **Decision**: la diarisation utilise `pyannote/speaker-diarization-3.1`, téléchargé
  UNE FOIS avec un token Hugging Face (gratuit, acceptation de licence) puis servi
  depuis le cache local. Si les poids sont absents, l'audio est transcrit SANS
  locuteurs et le document porte un avertissement — jamais d'échec.
- **Rationale**: seul composant à licence gated ; le token HF sert au téléchargement,
  pas à l'inférence — compatible SC-002 (ingestion hors-ligne une fois les modèles en
  cache). Whisper, BGE-M3, SigLIP sont non-gated.
- **Alternatives considered**: diarisation maison par clustering d'embeddings voix
  (qualité insuffisante), abandon de la diarisation (perd SC-004).

## R4 — ml-inference hors workspace uv

- **Decision**: `apps/ml-inference` est un projet uv indépendant (son propre lock,
  torch cu128 via index PyTorch). Le reste du monorepo ne dépend jamais de torch.
  Contrat d'échange = HTTP uniquement (`contracts/ml-inference.md`) ; `MLClient`
  (httpx) + `FakeMLClient` (vecteurs déterministes seedés par hash du texte) en tests.
- **Rationale**: `uv sync` racine reste < 30 s ; pin torch cu128 isolé (leçon
  HelixFace/HelixVoiceChanger : ce pin est fragile, on ne le mélange pas au reste).

## R5 — Vidéo : scènes par différence d'histogrammes ffmpeg

- **Decision**: extraction piste audio (`ffmpeg -vn`) → pipeline audio ; keyframes via
  filtre `select='gt(scene,0.3)'` de ffmpeg (+ 1 frame/60 s en plancher) ; chaque scène
  = Block Image avec timecode ; caption des keyframes = enrichissement optionnel
  (vision LLM), OCR local systématique sur les keyframes.
- **Rationale**: zéro dépendance lourde de plus (pas de PySceneDetect), ffmpeg fait
  tout ; qualité suffisante pour le deep-link par scène.

## R6 — OCR : RapidOCR (via docling) partout

- **Decision**: le moteur OCR de docling (RapidOCR/onnxruntime) sert pour les PDF
  scannés ET les images seules — un seul moteur, pas de tesseract système.
- **Rationale**: déjà dans la dépendance docling, FR/EN corrects, aucune installation
  système supplémentaire.

## R7 — Détection de langue par chunk

- **Decision**: `py-lingua` (lingua-language-detector) FR/EN/inconnu, appliqué au
  niveau du chunk.
- **Rationale**: léger, offline, précis sur textes courts.

## R8 — Google Drive OAuth

- **Decision**: flux « installed app » (client OAuth fourni par l'admin dans la config
  de la source, console admin → URL d'autorisation → code collé) ; tokens chiffrés
  Fernet en base (`sources.credentials`) ; sync par `changes.list` (page token
  persisté).
- **Rationale**: pas de secret plateforme embarqué (constitution I) ; delta natif de
  l'API Drive = SC-006 côté Drive.

## R10 — docling s'exécute dans ml-inference (pas dans core)

- **Decision**: docling dépend de torch (modèles layout/TableFormer) → il vit dans
  `apps/ml-inference`, exposé par `POST /extract/document` (multipart) qui retourne
  directement le **DocumentIR** JSON. `ml-inference` déclare `helixrag-core` en
  dépendance de chemin (core est léger) et importe `helixrag_core.ir` — un seul schéma,
  zéro drift. L'extracteur `office.py` de core devient un adaptateur MLClient ;
  `FakeMLClient.extract_document` rejoue des IR enregistrés en fixtures.
- **Rationale**: préserve R4 (workspace sans torch, `uv sync` léger, CI rapide) et
  centralise TOUT le lourd (docling, whisper, BGE-M3, SigLIP, OCR) dans le seul
  process GPU. Les tests unitaires du mapping utilisent des IR de référence committés,
  générés une fois par le service réel ; l'extraction réelle est validée live
  (quickstart) et en intégration.
- **Alternatives considered**: docling dans packages/core (torch CPU ~2,4 Go dans le
  workspace + téléchargement de modèles en CI — rejeté), extracteurs légers pymupdf
  (perte tableaux/OCR/structure — rejeté).

## R9 — Estimation de tokens pour le chunking

- **Decision**: heuristique `len(texte)/4` calibrée + bornes dures en caractères ;
  pas de tokenizer lourd dans le chunker.
- **Rationale**: le chunking vise des fenêtres cibles, pas une facturation exacte ;
  évite d'embarquer le tokenizer BGE-M3 dans core.
