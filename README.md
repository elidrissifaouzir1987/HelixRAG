# Omniscia (HelixRAG)

Plateforme RAG multimodale locale : ingérez toute forme de connaissance (PDF, Office,
images, audio, vidéo, code), corrélez-la via un graphe de connaissances, interrogez-la
dans un chat multi-modèle (Claude, GPT, Gemini, Ollama) — avec citations obligatoires et
fonctionnement **local-first** (aucune clé API requise pour ingérer et chercher).

> État : feature **001-socle** — monorepo, auth + RBAC + collections, design system, CI.
> Voir [docs/architecture.md](docs/architecture.md) (architecture validée) et
> [specs/](specs/) (cycle Spec Kit).

## Prérequis

- Python 3.13 + [uv](https://docs.astral.sh/uv/) · Node 24 + npm
- Docker (optionnel — référence de déploiement ; le dev natif fonctionne sans)

## Démarrage rapide (natif)

```powershell
uv sync                                   # backend (workspace core + api + workers)
copy infra\compose\.env.example .env      # puis renseigner les variables HELIXRAG_*
uv run --package helixrag-api uvicorn helixrag_api.asgi:app --reload --port 8000

cd apps\web
npm install
npm run dev                               # http://localhost:5173
```

API docs : http://localhost:8000/api/docs · Santé : http://localhost:8000/api/v1/health

## Démarrage rapide (Docker)

```bash
cp infra/compose/.env.example .env
docker compose -f infra/compose/docker-compose.dev.yml up
```

## Vérification

```powershell
.\scripts\verify.ps1     # ruff + mypy + pytest + eslint + tsc + vitest + build
```

## Structure

```
apps/       api (FastAPI) · workers (ARQ, 002+) · web (React/Vite) · ml-inference (002+)
packages/   core (domaine, services, stores) · shared-types (TS générés, 003+)
infra/      compose, Dockerfiles, k8s (006)
specs/      features Spec Kit · docs/ architecture & guides
```
