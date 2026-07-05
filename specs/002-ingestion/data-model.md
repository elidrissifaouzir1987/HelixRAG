# Data Model — 002-ingestion (migration 0002)

Conventions 001 : `id UUID`, timestamps naïfs UTC, types portables (R2 pour les
colonnes Postgres-spécifiques). Toutes les lectures utilisateur sont filtrées par
collections (via `sources.collection_id`).

## sources

| Colonne | Type | Notes |
|---|---|---|
| connector_slug | str(40) | `upload`, `folder`, `git`, `gdrive`, … (entry point) |
| name | str(120) | unique par collection |
| collection_id | UUID FK collections | collection cible (permissions) |
| config | JSON | validé par le `config_schema` du connecteur |
| credentials | bytes? | secrets chiffrés Fernet (jamais en clair, jamais sérialisés) |
| schedule | str? | expression cron ; null = manuel |
| status | enum `active\|paused\|error` | |
| cursor | JSON? | curseur de delta (page token Drive, SHA Git, mtimes…) |

## source_runs

| Colonne | Type | Notes |
|---|---|---|
| source_id | UUID FK | index |
| started_at / finished_at | datetime | |
| status | enum `running\|success\|error` | |
| stats | JSON | découverts/ingérés/inchangés/supprimés/échecs |
| error | str? | cause lisible |

## documents

| Colonne | Type | Notes |
|---|---|---|
| content_hash | str(64) unique | SHA-256 du contenu canonique → dédup exacte (FR-008) |
| title | str(300) | |
| doc_type | enum `pdf\|office\|text\|image\|audio\|video\|code` | filtre Bibliothèque |
| meta | JSON | auteur, dates source, langue dominante, EXIF, dépôt/chemin… |
| status | enum `active\|removed` | `removed` = supprimé à la source (FR-009) |

## document_locations

| Colonne | Type | Notes |
|---|---|---|
| document_id | UUID FK | |
| source_id | UUID FK | |
| path | str(1024) | chemin/URL d'origine ; unique (source_id, path) |
| first_seen_at / last_seen_at | datetime | |

## document_versions

| Colonne | Type | Notes |
|---|---|---|
| document_id | UUID FK | index |
| version_no | int | croissant par document |
| content_hash | str(64) | hash de CETTE version |
| blob_key | str(128) | clé BlobStore du fichier brut |
| is_current | bool | une seule à true par document (index partiel pg) |
| extracted_meta | JSON | métadonnées d'extraction (pages, durée, locuteurs…) |

## chunks

| Colonne | Type | Notes |
|---|---|---|
| version_id | UUID FK document_versions | index ; cascade |
| position | int | ordre dans le document |
| text | text | contenu servi au LLM (003) |
| kind | enum `text\|table\|code\|image\|av` | |
| section_path | JSON | ["Titre 1", "Sous-titre"] |
| page | int? | PDF/Office |
| t0 / t1 | float? | timecodes secondes (audio/vidéo) |
| lang | str(8)? | fr/en/None (R7) |
| embedding | EmbeddingVector(1024) | BGE-M3 ; JSON sur SQLite (R2) |
| image_embedding | EmbeddingVector(768)? | SigLIP, chunks image seulement (espace distinct, recherche visuelle 003+) |
| tsv | SearchText | tsvector Postgres (trigger 0002) ; TEXT sur SQLite |
| summary | str? | enrichissement optionnel |
| (thèmes) | — | les thèmes de l'enrichissement sont matérialisés comme `entities` de kind `other` liées au chunk (pas de colonne dédiée en 002) |
| hypothetical_questions | JSON? | idem |
| duplicate_of | UUID? FK chunks | near-dup ≥ 0,97 → exclu du service (FR-008) |

## entities / chunk_entities / graph_edges

| Table | Colonnes | Notes |
|---|---|---|
| entities | name str(200), normalized str(200) index, kind enum `person\|org\|project\|tech\|event\|other`, aliases JSON | upsert par (normalized, kind) |
| chunk_entities | chunk_id FK, entity_id FK, PK composite | mentions |
| graph_edges | src_kind+src_id, dst_kind+dst_id, relation str(30), weight float, evidence_chunk_id? | relations `mentions`, `co_occurs`, `authored_by`, `versions` posées en 002 ; requêtes en 004 |

## ingest_jobs

| Colonne | Type | Notes |
|---|---|---|
| document_id | UUID? FK | null tant que le document n'est pas créé |
| source_id | UUID FK | |
| collection_id | UUID FK | dénormalisé pour le filtrage de la file |
| filename | str(512) | affichage |
| blob_key | str(128)? | payload à traiter |
| status | enum `pending\|running\|done\|failed` | index |
| stage | str(30)? | fetch/extract/chunk/enrich/index (progression) |
| progress | float | 0–1 |
| error | str? | cause lisible (FR-002) |
| attempts | int | relance manuelle → +1 |

## Invariants

- **Tout-ou-rien** (FR-005) : `document_versions` + `chunks` + entités + arêtes d'une
  version sont écrits dans une transaction unique ; `is_current` bascule en dernier.
- **Dédup** (FR-008) : avant création, lookup `documents.content_hash` ; hit → nouvelle
  `document_locations` seulement.
- **Reprise** (SC-009) : au démarrage, jobs `running` → `pending` (ré-enfilés).
- **Permissions** (SC-007) : `documents` n'est jamais lu sans jointure
  `document_locations → sources → collections` ∩ collections de l'utilisateur
  (admin : tout).
