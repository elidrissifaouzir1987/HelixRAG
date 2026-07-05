# Contrat REST — ajouts 006 (admin uniquement sauf mention)

| Méthode | Route | Réponse |
|---|---|---|
| GET | `/admin/stats` | `{volumes: {documents, chunks, entities, conversations, users}, costs: {month_usd, total_usd, by_provider: [{provider, month_usd}], by_model: [{model_id, month_usd, messages}]}, quality: {no_source_rate_30d, top_documents: [{id, title, citations}] (10), recent_questions: [{content, created_at, model_id}] (20)}, health: {api: true, ml: bool, ollama: bool, pending_jobs, sources_in_error}, users: [{id, email, month_cost_usd, quota_usd}]}` |
| GET | `/admin/quota` | `{default_monthly_usd: float\|null}` |
| PUT | `/admin/quota` | corps `{default_monthly_usd: float\|null}` → 204 |
| PUT | `/admin/users/{id}/quota` | corps `{monthly_usd: float\|null}` (null = hérite du global) → 204 |
| POST | `/demo/seed` | 202 `{jobs}` — génère côté serveur le corpus de démo et l'ingère via la file (collection « Démo Omniscia » créée si absente) ; idempotent (dédup par hash) |

## Garde de quota (chat)

`POST /conversations/{id}/messages` (et duel, et regenerate) : si le modèle demandé a
un prix > 0 et que `consommation(mois) ≥ quota effectif(user)` → **402**
`quota_exceeded {limit_usd, spent_usd, resets_at}` AVANT tout stream. Les modèles à
prix 0 (locaux) ne sont jamais bloqués. En duel : si l'un des deux modèles est
bloqué, 402 avec le modèle en cause (pas de duel partiel).

## Frontend

- `/admin` (RequireAdmin) : page Administration — cartes volumes/coûts/santé,
  micro-graphes SVG (barres coût par modèle), tables top-documents / questions
  récentes / consommation par utilisateur (avec édition du quota inline), édition du
  quota global.
- Onboarding : si `GET /documents` renvoie `total: 0` → écran de bienvenue 3 étapes
  (remplace le WelcomeScreen du chat tant que vide) : ① Collection+documents (bouton
  « Charger le jeu de démo » admin → POST /demo/seed) ② progression (file existante)
  ③ « Poser ma première question » (brouillon pré-rempli). Dismiss persistant
  (localStorage `omniscia-onboarding-dismissed`). Code d'erreur `quota_exceeded`
  → message dédié avec consommation/plafond/échéance.
