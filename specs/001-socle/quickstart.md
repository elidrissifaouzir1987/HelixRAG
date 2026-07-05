# Quickstart — 001-socle

## Prérequis

- Python 3.13 + uv, Node 24 + npm. Docker facultatif (compose = référence déploiement).

## Démarrage natif (machine de dev sans Docker)

```powershell
# Backend
cd HelixRAG
uv sync                                  # installe le workspace (core, api, workers)
copy infra\compose\.env.example .env     # puis renseigner HELIXRAG_ADMIN_* et les secrets
uv run --package helixrag-api uvicorn helixrag_api.main:app --reload --port 8000
# SQLite de dev auto si HELIXRAG_DATABASE_URL absent d'un .env complet ? NON — fail-fast :
# toutes les variables obligatoires doivent être présentes (SC-004).

# Frontend
cd apps\web
npm install
npm run dev                              # http://localhost:5173 (proxy /api → :8000)
```

## Démarrage compose (machine avec Docker)

```bash
cp infra/compose/.env.example .env && docker compose -f infra/compose/docker-compose.dev.yml up
```

## Vérification (porte de sortie de la feature)

```powershell
uv run ruff check . ; uv run mypy .                    # lint + types backend
uv run pytest                                          # tests backend (SQLite)
cd apps\web ; npm run lint ; npx tsc --noEmit ; npm test ; npm run build
```

Attendu : tout vert, < 5 min au total (SC-006).

## Scénarios de validation manuelle

1. `GET http://localhost:8000/api/v1/health` → `status: ok`, `database: true`.
2. Ouvrir http://localhost:5173 → page de connexion ; se connecter avec
   `HELIXRAG_ADMIN_EMAIL`/`PASSWORD` → shell avec sidebar, rôle « admin » au menu.
3. Recharger → session conservée. Se déconnecter → retour login.
4. Retirer `HELIXRAG_JWT_SECRET` du `.env` → l'API refuse de démarrer en nommant la
   variable (SC-004).
5. Créer un user `member` + une collection sans l'affecter → connecté en member, la
   collection est absente ; accès direct → 404 (SC-003).
6. Parcours clavier complet login + shell ; toggle thème clair/sombre persistant (SC-005).
