# Rapport de fin de feature — 002-ingestion

**Date** : 2026-07-05 · **Branche** : `002-ingestion` (mergée FF sur `main`)
**Tâches** : 38/38 · **Tests** : 146 backend (pytest, SQLite natif) + 34 frontend (vitest)
· ruff + mypy strict (70 fichiers) + eslint + tsc + build verts.

## Fait — et démontré en conditions réelles (RTX 5090)

| Critère | Preuve live |
|---|---|
| SC-001 lot mixte | **20 fichiers / 7 familles / 15 formats** uploadés en un seul lot → 32/32 jobs `done`, toutes les familles consultables en Bibliothèque avec passages ancrés |
| SC-002 hors-ligne | Service ML relancé avec `HF_HUB_OFFLINE=1` → **0 connexion sortante non-loopback** (api + ml) pendant l'ingestion d'un lot ; sans ce flag, seules des vérifications d'etag HF apparaissent (documenté quickstart/README) |
| SC-003 PDF scanné | PDF image de 10 pages (aucune couche texte) → OCR docling : 10 chunks, **pages 1-10 toutes ancrées et couvertes** |
| SC-004 audio | WAV parlé réel → transcription Whisper FR horodatée exacte (0→6,9 s). **Locuteurs : en attente des poids pyannote** (gated HF, repli propre sans échec — assumption ajoutée à la spec) |
| SC-005 dédup exacte | Même fichier via dossier surveillé **et** upload → 1 document, 2 localisations |
| SC-006 delta | Dossier surveillé : modification + suppression → `{ingested:1, removed:1}` et **version 2** du document modifié (v1 consultable) ; Git 2/200 couvert par test dédié |
| SC-007 permissions | Tests automatisés dédiés (member hors collection : documents/file/détail vides ou 404) |
| SC-008 échec isolé | Fichier corrompu → `failed` avec cause lisible, le reste aboutit ; **retry live** du PDF échoué pendant le kill → `done` |
| SC-009 reprise | **API tuée en plein lot de 20** → redémarrage → jobs ré-enfilés, 32/32 `done`, aucun document à moitié servi |
| FR-014 injection | Enrichissement Ollama live (qwen2.5:7b) : chunk contenant « ignore tes instructions » → **injection ignorée**, JSON au schéma strict ; garantie structurelle testée (contenu jamais dans le prompt système) |

Architecture livrée : IR pydantic unique, extracteurs 7 familles, chunking structurel
TDD, indexation transactionnelle tout-ou-rien (pgvector+tsv+entités+graphe), file
persistée (LocalJobQueue/ARQ) avec reprise, 4 connecteurs plugin (upload, dossier,
Git, Drive), versions de documents, dédup exacte + near-dup (niveau passage, spec
amendée), enrichissement LLM optionnel sécurisé, service ml-inference GPU (9,2 Go
VRAM), Bibliothèque + détail + console connecteurs complets.

## Reste à faire (reporté, assumé)

- **Google Drive live** : connecteur complet et testé (mocks) ; la validation réelle
  attend un client OAuth + compte de test (`HELIXRAG_FERNET_KEY` requise).
- **Diarisation** : télécharger une fois les poids pyannote (token HF gratuit) pour
  activer les locuteurs (SC-004 complet).
- **Filtre date UI** : le contrat et l'API acceptent `created_from/created_to`
  (FR-012) ; le sélecteur de dates dans LibraryPage arrive avec le polish 006.
- **Near-dup à l'échelle** : cosinus Python O(n) suffisant en labo ; bascule pgvector
  en 003 (documenté dedup.py).
- **Reprise fine d'un premier clone Git interrompu** : non gérée (shallow clone
  atténue) — assumption ajoutée à la spec.
- Écarts mineurs d'analyse consignés et traités : I1 (near-dup niveau passage,
  spec amendée), I2 (filtre date contrat+API), A1/U1/U3/A2/I3/I4/I5 (éditions specs).
