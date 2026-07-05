# Data Model — 003-retrieval-chat (migration 0003)

Conventions 001/002 (UUID, timestamps naïfs UTC, types portables).

## conversations

| Colonne | Type | Notes |
|---|---|---|
| owner_id | UUID FK users | index ; cascade |
| title | str(200) | auto au premier échange, renommable |
| model_id | str(80) | modèle courant (changeable) |
| scope_collection_ids | JSON | [] = toutes les collections de l'utilisateur |
| status | enum `active\|archived` | archived réservé (006) |

## messages

| Colonne | Type | Notes |
|---|---|---|
| conversation_id | UUID FK | index ; cascade |
| position | int | ordre ; unique (conversation, position) |
| role | enum `user\|assistant` | |
| content | text | markdown ; assistant : texte final avec [n] |
| model_id | str(80)? | assistant seulement |
| usage | JSON? | {input_tokens, output_tokens, cost_usd} |
| state | enum `complete\|interrupted\|error` | FR-004/SC-008 |
| superseded_by | UUID? FK messages | régénération : l'ancienne réponse pointe la nouvelle |
| duel_group | UUID? | deux réponses du même duel partagent ce groupe |

## citations

| Colonne | Type | Notes |
|---|---|---|
| message_id | UUID FK | index ; cascade |
| chunk_id | UUID FK chunks | RESTRICT (une citation garde son passage) |
| rank | int | le `[n]` affiché ; unique (message, rank) |
| score | float | score rerank au moment de la réponse |
| snippet | str(500) | extrait mis en évidence |
| version_no | int | version du document au moment de la citation |
| was_cited | bool | fourni au modèle vs réellement cité dans le texte |

## llm_credentials

| Colonne | Type | Notes |
|---|---|---|
| provider | str(40) unique | anthropic / openai / gemini / openai_compatible |
| encrypted_key | bytes | Fernet (fernet_key requise) ; JAMAIS sérialisée |
| base_url | str(300)? | endpoint générique |
| status | enum `unverified\|valid\|invalid` | mis à jour par « tester la connexion » |
| verified_at | datetime? | |

## answer_traces (FR-015, admin)

| Colonne | Type | Notes |
|---|---|---|
| message_id | UUID FK unique | cascade |
| rewritten_queries | JSON | requêtes issues de la réécriture |
| candidates | JSON | [{chunk_id, source ∈ vector\|lexical\|graph, rank, score}] top-40 |
| kept | JSON | chunk_ids retenus après rerank + seuil |
| timings_ms | JSON | par étape |

## Invariants

- Citations construites côté serveur : `rank` ∈ passages fournis, sinon non résolu (R5).
- Scope : `retrieve()` reçoit toujours `user` + `scope_collection_ids` et intersecte
  avec les collections autorisées DANS la requête (SC-005).
- `messages.state=interrupted` : contenu partiel conservé, régénération autorisée.
- Suppression de conversation → cascade messages/citations/traces ; les chunks cités
  ne sont jamais supprimés par ce chemin (RESTRICT).
