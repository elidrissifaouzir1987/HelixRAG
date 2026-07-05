# Contrat REST v1 — ajouts 003-retrieval-chat

Conventions 001/002 (Bearer, enveloppe erreur, 404 non visible). SSE : voir sse.md.

## Recherche (débogage / panneau recherche)

| Méthode | Route | Corps | Réponse |
|---|---|---|---|
| POST | `/search` | `{query, collection_ids?, limit?=10}` | `{passages: PassageOut[], timings_ms}` — sans LLM |

`PassageOut = {chunk_id, document: {id, title, doc_type}, text, snippet, score,
section_path, page, t0, t1, version_no}`

## Conversations

| Méthode | Route | Corps | Réponse |
|---|---|---|---|
| GET | `/conversations` | — | `ConversationOut[]` (récence desc, du user) |
| POST | `/conversations` | `{model_id, scope_collection_ids?}` | 201 `ConversationOut` |
| PATCH | `/conversations/{id}` | `{title?, model_id?, scope_collection_ids?}` | `ConversationOut` |
| DELETE | `/conversations/{id}` | — | 204 |
| GET | `/conversations/{id}/messages` | — | `MessageOut[]` (avec citations résolues) |

`ConversationOut = {id, title, model_id, scope_collection_ids, updated_at, message_count}`
`MessageOut = {id, position, role, content, model_id, usage, state, duel_group,
citations: CitationOut[]}`
`CitationOut = {rank, chunk_id, document_id, document_title, doc_type, snippet,
section_path, page, t0, t1, version_no, was_cited}`

## Chat (SSE)

| Méthode | Route | Corps | Réponse |
|---|---|---|---|
| POST | `/conversations/{id}/messages` | `{content, duel_model_id?}` | **SSE** (sse.md) ; 409 `generation_in_progress` si un flux est actif |
| POST | `/conversations/{id}/regenerate` | `{}` | **SSE** — régénère la dernière réponse |
| POST | `/conversations/{id}/duel/choose` | `{message_id}` | 204 — branche retenue, l'autre marquée supersédée |

## Providers & modèles (admin pour les écritures)

| Méthode | Route | Corps | Réponse |
|---|---|---|---|
| GET | `/models` | — | `ModelOut[]` — catalogue + dispo (`available` selon clés/Ollama) |
| GET | `/providers` | — | `[{provider, status, verified_at, base_url?}]` (admin ; jamais la clé) |
| PUT | `/providers/{provider}` | `{api_key, base_url?}` | 204 — write-only |
| POST | `/providers/{provider}/verify` | — | `{status}` — appel de test réel |
| DELETE | `/providers/{provider}` | — | 204 |

`ModelOut = {id, provider, label, quality, speed, price_in, price_out, available}`

## Viewer

| Méthode | Route | Réponse |
|---|---|---|
| GET | `/documents/{id}/versions/{no}/blob` | fichier brut (inline, Content-Type sûr, permissions vérifiées) |
| GET | `/documents/{id}/versions/{no}/transcript` | `{segments: [{t0, t1, text, chunk_id}]}` (docs audio/vidéo) |

## Traces (admin)

| Méthode | Route | Réponse |
|---|---|---|
| GET | `/admin/traces/{message_id}` | `AnswerTraceOut` (requêtes, candidats, retenus, timings) |
