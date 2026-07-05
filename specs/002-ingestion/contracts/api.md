# Contrat REST v1 — ajouts 002-ingestion

Conventions 001 (Bearer, enveloppe d'erreur, 404 pour ressource non visible).
Écritures sources/documents : admin. Upload : membre de la collection (viewer exclu).

## Uploads

| Méthode | Route | Corps | Réponse |
|---|---|---|---|
| POST | `/uploads` | multipart : `collection_id` + fichiers[] | 202 `{jobs: IngestJobOut[]}` — un job par fichier ; 413 `file_too_large` ; 415 `unsupported_format` |

## File d'ingestion

| Méthode | Route | Réponse |
|---|---|---|
| GET | `/ingest/jobs?status=&collection_id=&limit=&offset=` | `IngestJobOut[]` (filtré par collections du user) |
| POST | `/ingest/jobs/{id}/retry` | 202 `IngestJobOut` — uniquement si `failed` |

`IngestJobOut = {id, filename, status, stage, progress, error, document_id,
source_id, collection_id, created_at, updated_at}`.
La page Connecteurs/File **polle** ce endpoint (2 s) tant qu'il existe des jobs actifs.

## Documents (Bibliothèque)

| Méthode | Route | Réponse |
|---|---|---|
| GET | `/documents?doc_type=&source_id=&collection_id=&status=&q=&created_from=&created_to=&limit=&offset=` | `{items: DocumentOut[], total}` — `q` filtre sur le titre ; `created_from`/`created_to` = bornes ISO 8601 (FR-012) |
| GET | `/documents/{id}` | `DocumentDetailOut` |
| GET | `/documents/{id}/chunks?version_no=&limit=&offset=` | `{items: ChunkOut[], total}` |

`DocumentOut = {id, title, doc_type, status, collection: {id, name}, locations_count,
current_version_no, created_at, updated_at}`
`DocumentDetailOut = DocumentOut + {meta, locations: [{source_name, connector_slug,
path, last_seen_at}], versions: [{version_no, created_at, is_current, content_hash}]}`
`ChunkOut = {id, position, kind, text, section_path, page, t0, t1, lang, summary,
entities: [{name, kind}], is_duplicate}`

## Sources (connecteurs)

| Méthode | Route | Corps | Réponse |
|---|---|---|---|
| GET | `/connectors` | — | `[{slug, title, description, config_schema}]` (schéma JSON → formulaire auto) |
| GET | `/sources` | — | `SourceOut[]` (filtré par collections) |
| POST | `/sources` | `{connector_slug, name, collection_id, config, schedule?}` | 201 `SourceOut` ; 422 si config invalide vs schéma |
| PATCH | `/sources/{id}` | `{name?, config?, schedule?, status?}` | `SourceOut` |
| DELETE | `/sources/{id}` | — | 204 — la source et ses runs disparaissent ; les documents restent `active` (leur localisation liée est retirée ; un document sans plus aucune localisation passe `removed`) |
| POST | `/sources/{id}/sync` | — | 202 `{run_id}` ; 409 `sync_in_progress` si déjà en cours |
| GET | `/sources/{id}/runs?limit=` | — | `SourceRunOut[]` |

`SourceOut = {id, connector_slug, name, collection: {id, name}, config (secrets
expurgés), schedule, status, cursor_summary, last_run: SourceRunOut?, created_at}`
`SourceRunOut = {id, started_at, finished_at, status, stats, error}`

## Google Drive (autorisation)

| Méthode | Route | Notes |
|---|---|---|
| POST | `/sources/{id}/gdrive/authorize` | corps `{code}` — échange du code OAuth collé par l'admin ; l'URL d'autorisation est fournie dans `SourceOut.config.authorize_url` tant que non autorisé |
