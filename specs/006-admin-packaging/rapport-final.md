# Rapport final — 006-admin-packaging (dernière feature)

**Branche** : `006-admin-packaging` · **Période** : 2026-07-06 · **Statut : LIVRÉE — 14/14 tâches**

## Ce qui a été fait

### US1 — Administration & quotas (T001-T004)
- `analytics_service.py` : agrégats SQL portables calculés à la demande — volumes
  (documents actifs, passages, entités, conversations, utilisateurs), coûts mois/total
  par fournisseur (catalogue → « autre ») et par modèle (+ nb messages), taux
  « aucune source » 30 j (texte fixe `NO_SOURCE_ANSWER`), top 10 documents par
  citations effectives (`was_cited`), 20 dernières questions, consommation par
  utilisateur, santé (ML/Ollama sondés sans jamais lever, jobs, sources en erreur).
- `quota_service.py` + migration 0006 (`users.monthly_cost_quota_usd`) : quota
  effectif = surcharge user → global (`app_settings`) → illimité ; garde **402
  `quota_exceeded {limit_usd, spent_usd, resets_at}` AVANT tout stream** sur les
  3 chemins (message, duel — les deux modèles —, regenerate) ; les modèles à prix 0
  ne sont jamais bloqués (constitution I).
- Routes `GET /admin/stats`, `GET/PUT /admin/quota`, `PUT /admin/users/{id}/quota`
  (AdminDep partout, écritures auditées) ; UI `/admin` : cartes volumes/coûts/santé,
  micro-barres SVG maison par modèle, tables top-docs/questions/consommation avec
  **édition de quota inline** + quota global.

### US2 — Onboarding & démo (T005-T007)
- `helixrag_core.demo` (+ CLI `seed/generate_demo.py`) : corpus synthétique
  **16 fichiers / 6 familles** (md, txt, py, ts, pdf, docx, pptx, xlsx, png, wav),
  contenus alignés sur `eval/dataset.jsonl` ; `POST /demo/seed` (admin, 202) injecte
  par le pipeline d'upload standard, **idempotent** (dédup sha256 + jobs en vol).
- Onboarding 3 étapes sur corpus vide : seed en un clic (admin) / message adapté
  (member), progression d'ingestion en direct, première question pré-remplie,
  « passer » persistant (`omniscia-onboarding-dismissed`) ; message 402 dédié dans
  le fil (plafond, consommé, échéance, suggestion de modèle local).

### US3 — Docs & déploiement (T008-T010)
- README final + `docs/{installation,administration,connecteurs}.md` +
  `docs/architecture.md` rafraîchi (« État final réel ») ; squelette de connecteur
  `examples/connectors/static_pages.py` **compilé, importé et exercé** contre le
  protocole réel (maintenant gardé par un test CI anti-drift).
- `infra/k8s/` : 9 manifestes commentés (namespace, secrets exemple, pg+redis,
  api avec initContainer alembic, workers, ml GPU, web, ingress) — validés à sec
  (parse YAML, kubectl absent, documenté). 3 écarts docs↔réalité corrigés.

### US4 — Passes qualité (T011-T014)
- **T011 revue 3 agents** (delta `b78cedc..HEAD`, 149 fichiers) : **2 majeurs +
  5 mineurs confirmés, tous corrigés** (`22216fc`) — voir « Défauts trouvés ».
- **T012 audit UI** : AdminPage inspectée live (snapshot a11y complet : régions,
  table, aria-labels, `role="img"` sur les barres), édition de quota **prouvée
  bout-en-bout dans le navigateur** (PUT → API → 100 $ → reset null).
- **T013** : analyse croisée (0 CRITICAL/HIGH, 3 MEDIUM, 4 LOW — toutes traitées),
  ce rapport + `rapport-projet.md`.
- **T014** : merge FF vers `main` — projet livré.

## Preuves live (SC)

| SC | Résultat |
|---|---|
| SC-001 | `/admin/stats` croisé SQL : **7/7 indicateurs exacts** (documents 30 actifs, chunks 111, entités 334, conversations 23, users 1, total 0,112339 $, top-doc 10 citations) |
| SC-002 | Quota global 0,001 $ → message Claude : **402 `quota_exceeded`** avec détail exact **avant tout stream** ; message Ollama : streamé librement ; remise à null → 204, débloqué |
| SC-003 | Instance **base vierge** → seed 16 jobs (0,5 s) → ingestion → **réponse en 23 s** (budget : 300 s) |
| SC-004 | Éval réelle sur corpus démo : **rappel 15/15 (100 %)**, hors-corpus 3/3 « aucune source », citation `[1]` **effectivement résolue** (`cited_ranks: [1]`) sur « Comment installer Ollama ? » |
| SC-005 | 9 manifestes parsés OK ; toutes les commandes des guides exécutées telles quelles (T010, agent docs) |
| SC-006 | Revue : 0 défaut confirmé sans correction ; audit UI : 0 écart bloquant |
| SC-007 | Suite complète chronométrée — voir rapport-projet.md (backend ruff+mypy+pytest+éval, frontend lint+tsc+vitest+build, tout vert) |

## Défauts trouvés par les passes qualité (tous corrigés — `22216fc` + `a629214`)

1. **[majeur]** `POST /demo/seed` importait reportlab/docx/pptx/openpyxl/PIL (groupe
   dev) → ImportError dans une image `--no-dev` ; désormais chaque générateur binaire
   est sauté individuellement s'il manque, le corpus texte+code (porteur de toute
   l'éval) est toujours semé.
2. **[majeur]** Sonde santé ML sans borne (client httpx partagé à timeout 600 s) →
   un ML joignable mais gelé bloquait `/admin/stats` ; bornée à 2 s (`wait_for`).
3. **[mineur]** 409 `generation_in_progress` : fenêtre check-then-acquire →
   acquisition non bloquante du verrou.
4. **[mineur]** Re-seed pendant l'ingestion re-enfilait les mêmes fichiers → dédup
   étendue aux jobs pending/running.
5. **[mineur]** Hover du graphe latché sur un id disparu après refiltrage → reset à
   chaque changement de données.
6. **[mineur]** Échéance de quota « le  » (vide) si `resets_at` non parseable → gardée.
7. **[mineur]** `max_results` recherche web non borné à la soumission → clamp 1..20.
   + CI : `eval --structural` réellement exécutée (les docs l'annotaient « (CI) »).

Trouvés en live pendant les SC (commit `a629214`) : `pool_pre_ping` (500 « no active
connection » après déconnexion client en plein SSE) et **busy timeout SQLite 30 s**
(« database is locked » sur 16 ingestions concurrentes, 1 job/16 échoué puis rattrapé
par le re-seed idempotent).

## Limites connues / notes

- `formatDate` affiche les horodatages naïfs du backend dans le fuseau du navigateur
  (convention appliquée à toute l'app) : l'échéance de quota peut reculer d'un jour
  pour un utilisateur en fuseau négatif. Assumé au labo (UTC+1/+2).
- L'onboarding « latché » réapparaît sur « Nouvelle conversation » tant qu'aucune
  question n'a été posée ni « passer » cliqué — voulu (les étapes ②③ doivent pouvoir
  se cocher pendant l'ingestion).
- Le taux « aucune source » repose sur le texte fixe `NO_SOURCE_ANSWER` : ne jamais
  le reformuler sans migration (note ajoutée à administration.md).
- Captures d'écran du README : 3 placeholders `[ ]` à réaliser manuellement.

## Chiffres

- **Tests** : backend **307** (305 + bornes corpus + anti-drift squelette) ·
  frontend **100** vitest · éval structurelle rappel 100 % / aucune-source 100 % /
  0 citation cassée.
- **Gate** : ruff + mypy strict (124 fichiers) + pytest + éval + eslint + tsc +
  vitest + build — tout vert (SC-007 chronométré au rapport-projet).
