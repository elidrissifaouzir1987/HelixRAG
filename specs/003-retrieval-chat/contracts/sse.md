# Contrat SSE — flux de réponse chat

`POST /api/v1/conversations/{id}/messages` (et `/regenerate`) répond en
`text/event-stream`. Chaque événement : `event: <type>` + `data: <JSON>`.

| Ordre | event | data | Notes |
|---|---|---|---|
| 1 | `message_start` | `{message_id, model_id, duel_model_ids?}` | id du message assistant créé (état streaming) |
| 2 | `citations` | `{passages: CitationOut[]}` | passages fournis au modèle (was_cited=false), émis AVANT le texte — le panneau sources s'affiche immédiatement |
| 3…n | `delta` | `{text, message_id?}` | fragments de texte ; en duel, `message_id` distingue les deux flux entrelacés |
| n+1 | `citations_final` | `{cited_ranks: [int], message_id?}` | ranks réellement cités dans le texte final |
| n+2 | `usage` | `{input_tokens, output_tokens, cost_usd, message_id?}` | |
| n+3 | `suggestions` | `{items: [str]}` | 2-3 questions de suivi (absent en duel) |
| fin | `done` | `{message_id, state: "complete"}` | |
| — | `error` | `{code, message, message_id?}` | ex. `provider_error`, `no_source` n'est PAS une erreur (le texte l'explique) ; le message passe `state=interrupted\|error` |

Interruption client (fermeture du fetch) → le serveur finalise le message en
`interrupted` avec le partiel. En duel, deux séquences delta/citations_final/usage
(une par `message_id`), un seul `done` final.
