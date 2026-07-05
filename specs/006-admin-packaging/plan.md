# Implementation Plan: Administration, onboarding & packaging final

**Branch**: `006-admin-packaging` | **Date**: 2026-07-06 | **Spec**: [spec.md](spec.md)

## Summary

Agrégats analytics à la demande (SQL sur tables existantes) + quota mensuel de coût
(app_settings global + surcharge users, garde dans le chat), page Administration
(dashboard cartes + listes, micro-graphes SVG maison), onboarding « corpus vide »
(3 étapes + seed démo un clic), seed/ générateur + loader API, docs complètes,
k8s de base, puis passes qualité (/code-review, audit UI, rapport de projet).

## Technical Context

**Aucune dépendance nouvelle** (ni backend ni frontend — micro-graphes en SVG
maison, pas de lib de charts). **Storage** : migration 0006 minimale —
`users.monthly_cost_quota_usd float?` (surcharge par utilisateur) ; le quota global
vit dans app_settings (`quota.default_monthly_usd`). Consommation = SUM(usage.cost_usd)
des messages assistants du mois courant (index existant suffisant au labo).

**Décisions** :
- R1 **Analytics à la demande** : un service `analytics_service.py` d'agrégats SQL
  (portables) ; pas de tables de stats, pas de tâche de fond — exact et simple à
  l'échelle labo. Réponses admin uniquement.
- R2 **Garde de quota** : dans la route messages (et duel), AVANT le stream : si le
  modèle choisi a un prix > 0 ET consommation mois ≥ quota effectif (surcharge user
  sinon global sinon illimité) → 402 `quota_exceeded {limit, spent, resets_at}` ;
  modèles locaux exemptés par construction (prix 0).
- R3 **Onboarding** : côté client, déclenché par `documents.total == 0` (info déjà
  accessible) + dismiss localStorage ; « Charger la démo » = POST /demo/seed (admin,
  202 → jobs file existante) qui uploade le corpus seed/ généré CÔTÉ SERVEUR
  (générateur python réutilisant les recettes des fixtures/batch — reportlab &
  python-docx en dépendances du GÉNÉRATEUR seulement, groupe dev).
- R4 **Docs** : docs/ (installation.md, administration.md, connecteurs.md avec
  squelette compilable testé par un test d'import, architecture.md rafraîchi) +
  README réécrit ; captures = placeholders listés (viewport preview non fiable).
- R5 **k8s** : infra/k8s/*.yaml commentés (namespace, secrets exemple, deployments
  api/web/workers/ml + pg + redis, services, ingress exemple) ; validation à sec
  `kubectl apply --dry-run=client` si kubectl présent, sinon parse YAML python
  (documenté).
- R6 **Passes qualité** : /code-review (effort medium) sur le delta des features
  004-006 avec corrections ; audit UI grille impeccable appliqué par écran avec
  corrections ; rapport-projet.md final (6 phases, preuves, limites).

## Constitution Check

| Principe | Impact 006 | Statut |
|---|---|---|
| I. Local-first | Seed démo sans clé ; quota n'affecte jamais les modèles locaux | ✅ |
| II. Citations | Analytics EXPLOITE les citations (top documents) ; rien n'y déroge | ✅ |
| III. Contenu = donnée | Aucun nouveau chemin LLM | ✅ |
| IV. Interfaces | Agrégats via services core ; aucune requête directe en route | ✅ |
| VI. Permissions | Dashboard/quotas = admin ; stats jamais exposées aux members | ✅ |
| VII. Qualité | La feature EST la porte qualité finale (revue, audit, éval, rapport) | ✅ |

## Project Structure

```text
packages/core : services/analytics_service.py, services/quota_service.py,
  migration 0006 (users.monthly_cost_quota_usd)
apps/api : routers/admin_stats.py (/admin/stats, /admin/quota GET/PUT,
  /admin/users/{id}/quota PUT), /demo/seed (admin) ; garde quota dans conversations
apps/web : pages/AdminPage.tsx (+ admin/*) — cartes, micro-SVG, listes ;
  Onboarding (bandeau/étapes sur ChatPage ou page dédiée /welcome) ; strings
seed/ : generate_demo.py (corpus synthétique versionné) + load_demo côté serveur
docs/ : installation.md, administration.md, connecteurs.md, architecture.md (maj)
infra/k8s/ : manifestes commentés
README.md : réécriture finale
```

## Complexity Tracking

Aucune violation — section vide.
