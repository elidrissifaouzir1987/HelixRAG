# Rapport de fin de feature — 005-web-agentique

**Date** : 2026-07-06 · **Branche** : `005-web-agentique` (mergée FF sur `main`)
**Tâches** : 17/17 · **Tests** : 282 backend + 87 frontend · ruff/mypy strict (119
fichiers)/eslint/tsc/build verts · éval RAG non régressée · migration 0005.

## Fait — démontré live

| Critère | Preuve |
|---|---|
| SC-001 bascule auto | Question hors corpus, web activé → `web_search searching→done (2)`, **2 pages réellement fetchées sur Internet** (MDN, python.org) et fournies au modèle ; réponse honnête quand elles ne couvrent pas la question (zéro hallucination) — 3,3 s |
| SC-002 vie privée | Question interne (budget) → **0 événement web**, réponse interne correcte ; question interne « riche » (HTTP, Python — présents dans le corpus réel) → pas de bascule non plus (déclencheur corrigé : corpus vide uniquement) |
| SC-003 force_web | Depuis une conversation web-désactivé → **python.org réellement cité `[2]`** dans la réponse (5,4 s) — le consentement explicite prime |
| SC-004 crawler | Serveur HTTP local : 3 pages ingérées, page interdite par robots.txt absente, re-sync idempotent, modification → 1 seul retraitement (tests avec le run_sync réel) |
| SC-005 RSS | N entrées → N documents ; +1 entrée → +1 document |
| SC-006 SP/Confluence | Suites mock complètes (découverte/delta/401 actionnable/**secret jamais dans les logs** — testé) ; live différé (comptes requis, comme Drive) |
| SC-007 | Éval structurelle OK, permissions inchangées, panneau Corpus/Web scindé |

**Moteur de recherche tiers** : les instances SearXNG publiques bloquent l'API JSON
(anti-bot) — la validation live utilise un stub local AU CONTRAT SearXNG renvoyant de
vraies URLs : le client SearXNG réel, le fetch Internet réel, l'extraction, la fusion
et les citations sont exercés en conditions réelles ; seul le moteur tiers est simulé
(mocks unitaires par ailleurs ; brancher une instance auto-hébergée = compose
`searxng` fourni, ou clé Brave dans Réglages).

**3 bugs réels trouvés PAR le live** (commit `bf5af38`) : déclencheur à seuil absolu
incompatible avec l'échelle du reranker (bascule sur des réponses internes valides →
remplacé par « corpus vide », seuil = réglage avancé) ; User-Agent httpx par défaut
refusé par les sites (→ UA navigateur ; wikimedia bloque au niveau réseau, documenté) ;
base de dev SQLite non migrée par create_all (→ migration en place, corpus préservé,
limitation documentée).

## Écarts d'analyse tranchés (0 critique)

- **I1** : `force_web` = consentement explicite ponctuel (409 seulement sans
  fournisseur) — contrat aligné sur l'implémentation, prouvé live.
- **C1** : test FR-005 ajouté (aucun document créé par une fusion web).
- I2/A1/A2 : docs resynchronisées (app_settings autoritaires, snippet réutilisé).

## Reste à faire (reporté, assumé)

- Live SearXNG auto-hébergé / Brave : à brancher quand un des deux existe (compose ou
  clé) — toute la chaîne aval est prouvée.
- SharePoint/Confluence live : comptes requis (mocks exhaustifs en attendant).
- `create_all` dev ne migre pas les colonnes : documenté ; passage sur Postgres
  compose ou reset de la base de dev pour les prochaines migrations (006 en parlera).
