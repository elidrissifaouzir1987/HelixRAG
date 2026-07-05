# Contrat REST v1 — ajouts 004-graphe

Conventions habituelles. Tout est filtré par les collections de l'utilisateur (R1).

| Méthode | Route | Réponse |
|---|---|---|
| GET | `/graph?entity_kind=&collection_id=&q=&limit=400` | `{nodes: [{id, kind: "entity"\|"document", label, entity_kind?, doc_type?, degree}], edges: [{src, dst, relation, weight}], truncated: bool, total_nodes}` |
| GET | `/graph/entities/{id}` | `{entity: {id, name, kind, aliases, degree}, mentions: [{chunk_id, document_id, document_title, snippet, section_path, page, t0}], documents: [{id, title, doc_type, mention_count}]}` |
| GET | `/graph/entities/{id}/timeline` | `{items: [{date, date_source: "source"\|"ingestion", document: {...}, passages: [{chunk_id, snippet, ...}]}]}` ordonné |
| GET | `/graph/entities/{id}/map?depth=2` | même forme que /graph (sous-graphe centré) |
| GET | `/documents/{id}/related` | `{items: [{document: {...}, strength, reasons: [{type: "shared_entities"\|"version"\|"co_mention", detail}]}]}` |
| POST | `/documents/{id}/contradictions` | **Synchrone** (corpus labo ; candidats bornés par la fenêtre de similarité, verdicts mémorisés → 2e appel quasi instantané) : `{pairs: [{a, b, justification}], judged_candidates, model_id}` ; 409 `llm_required` sans modèle. Rôle : tout utilisateur ayant la visibilité du document (member) — le jugement tourne sur le modèle d'enrichissement configuré |
| POST | `/graph/extract` | corps `{collection_id?}` (admin) → 202 `{jobs}` ; idempotent ; 409 si extraction déjà en cours sur le même périmètre |

## Chat — mode recherche approfondie

`POST /conversations/{id}/messages` accepte `deep_search: true`. Événements SSE
supplémentaires AVANT le flux standard :

| event | data |
|---|---|
| `plan_step` | `{index, label, tool: "search"\|"timeline"\|"entity_map"\|"related"\|"finish", status: "running"\|"done"\|"empty"\|"error", found?: int}` — émis à chaque début/fin d'étape |

La synthèse suit ensuite le contrat 003 (citations, usage, done) ; la bibliographie
est la liste `citations` finale (dédupliquée serveur). `suggestions` absent en deep
search. Le plan est persisté dans la trace admin du message.
