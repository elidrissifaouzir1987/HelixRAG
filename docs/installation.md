# Installation — Omniscia (HelixRAG)

Deux modes sont supportés : **natif** (dev Windows, le plus rapide à itérer) et
**Docker Compose** (référence de déploiement local, sept services). Les deux
partagent le même fichier `.env` à la racine du dépôt.

---

## Prérequis

| Composant | Version | Rôle |
|---|---|---|
| Python | 3.13 | backend (`packages/core`, `apps/api`, `apps/workers`) |
| [uv](https://docs.astral.sh/uv/) | récent | gestion du workspace + venvs |
| Node.js | 24 | frontend (`apps/web`) |
| GPU NVIDIA | — | service `ml-inference` (torch CUDA) |
| ffmpeg | — | extraction audio/vidéo (`winget install ffmpeg`) |
| Ollama | optionnel | chat / enrichissement 100 % local |
| Docker | optionnel | mode compose |

**VRAM (mesuré, RTX 5090, chargement paresseux — chaque modèle n'occupe la VRAM
qu'après son premier appel) :**

| État | VRAM ≈ |
|---|---|
| service ML démarré, aucun modèle | ~0 Go |
| + BGE-M3 (embeddings texte) | ~2,5 Go |
| + SigLIP (embeddings image) | ~0,5 Go |
| + faster-whisper large-v3 (transcription) | ~3,2 Go |
| + BGE-reranker-v2-m3 (rerank) | ~2,3 Go |
| **tout chargé** | **~11 Go** |

OCR (RapidOCR) et extraction (docling) tournent principalement sur CPU.

---

## Mode natif (Windows, dev)

### 1. Backend (workspace uv)

```powershell
uv sync
```

Installe `packages/core`, `apps/api`, `apps/workers` et leurs dépendances dans un
seul environnement (`.venv` à la racine). Le service ML est **exclu** de ce
workspace (voir §3).

### 2. Configuration `.env`

```powershell
copy .env.example .env
```

Puis éditer `.env`. Variables (préfixe `HELIXRAG_`) :

```dotenv
# ── Cœur (001) ──
HELIXRAG_ENV=dev                       # dev | test | prod
HELIXRAG_DATABASE_URL=sqlite+aiosqlite:///./data/helixrag.sqlite3
#   Prod / retrieval réel : postgresql+asyncpg://user:pass@localhost:5432/helixrag
HELIXRAG_JWT_SECRET=<32 caractères minimum>          # OBLIGATOIRE, fail-fast
HELIXRAG_ADMIN_EMAIL=admin@omniscia.dev              # compte admin bootstrap
HELIXRAG_ADMIN_PASSWORD=<12 caractères minimum>      # OBLIGATOIRE
HELIXRAG_COOKIE_SECURE=false                         # true derrière HTTPS
# HELIXRAG_REDIS_URL=redis://localhost:6379/0        # absent → file de jobs locale

# ── Ingestion (002) ──
HELIXRAG_ML_INFERENCE_URL=http://127.0.0.1:8100
HELIXRAG_BLOB_DIR=./data/blobs
HELIXRAG_MAX_UPLOAD_MB=500
HELIXRAG_INGEST_CONCURRENCY=2
HELIXRAG_DEDUP_THRESHOLD=0.97
# HELIXRAG_ENRICHMENT_LLM=ollama:qwen2.5:7b          # "provider:modele" ; vide = off
HELIXRAG_OLLAMA_URL=http://127.0.0.1:11434
# HELIXRAG_FERNET_KEY=<clé Fernet>                   # requise pour stocker des secrets

# ── Retrieval & chat (003) ──
HELIXRAG_RETRIEVAL_TOP_K=60            # candidats par liste (vecteur / lexical) avant RRF
HELIXRAG_RRF_K=60                      # constante RRF (score = Σ 1/(k + rang))
HELIXRAG_RERANK_TOP_N=40              # passages soumis au reranker cross-encoder
HELIXRAG_RETRIEVAL_MAX_PASSAGES=10   # passages retenus au maximum après seuil
HELIXRAG_RETRIEVAL_MIN_SCORE=0.005   # seuil post-rerank ; sous ce score → aucune source
HELIXRAG_CHAT_MAX_QUESTION_CHARS=8000
```

> Les **clés des fournisseurs cloud** (Anthropic, OpenAI, Gemini, Brave) ne se
> mettent **jamais** dans `.env` : elles s'enregistrent via l'administration
> (write-only, chiffrées Fernet). Il faut alors que `HELIXRAG_FERNET_KEY` soit
> défini. Générer une clé :
>
> ```powershell
> uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
> ```

Toute variable **obligatoire absente ou invalide arrête le démarrage** (fail-fast,
avec un message listant les variables fautives).

### 3. Service ML (GPU) — projet uv indépendant

```powershell
cd apps\ml-inference
uv sync                              # torch cu128 (~3,3 Go) + modèles au 1er appel
uv run uvicorn helixrag_ml.main:app --port 8100
```

`GET http://127.0.0.1:8100/health` doit répondre `{"status":"ok","device":"cuda",…}`.

Les modèles se téléchargent depuis Hugging Face **au premier appel** de chaque
endpoint (`/embed/text`, `/rerank`, `/embed/image`, `/transcribe`, `/ocr`,
`/extract/document`) puis sont servis du cache (`~/.cache/huggingface`).

**Mode hors-ligne strict** (après le premier téléchargement) — zéro connexion
sortante :

```powershell
$env:HF_HUB_OFFLINE=1 ; $env:TRANSFORMERS_OFFLINE=1
uv run uvicorn helixrag_ml.main:app --port 8100
```

**Diarisation** (locuteurs, optionnelle) : accepter la licence
`pyannote/speaker-diarization-3.1` sur Hugging Face, puis `uv sync --extra
diarization` et un `HF_TOKEN` pour le téléchargement unique. Sans elle,
`/transcribe` répond `diarized: false` (jamais d'erreur).

### 4. API + workers

```powershell
uv run --package helixrag-api uvicorn helixrag_api.asgi:app --reload --port 8000
```

En natif sans Redis, l'ingestion s'exécute dans le process API (`LocalJobQueue`).
Avec `HELIXRAG_REDIS_URL` défini, un worker ARQ séparé prend le relais :

```powershell
uv run arq helixrag_workers.main.WorkerSettings
```

### 5. Frontend

```powershell
cd apps\web
npm install
npm run dev                          # http://localhost:5173
```

### Raccourci

```powershell
.\scripts\dev.ps1                    # API (8000) + web (5173) — le ML reste à part
```

- API docs : http://localhost:8000/api/docs
- Santé : http://localhost:8000/api/v1/health

---

## Mode Docker Compose

```bash
cp .env.example .env
# renseigner au minimum : POSTGRES_PASSWORD, HELIXRAG_JWT_SECRET,
# HELIXRAG_ADMIN_EMAIL/PASSWORD, HELIXRAG_FERNET_KEY
docker compose -f infra/compose/docker-compose.dev.yml up
```

Services démarrés (`infra/compose/docker-compose.dev.yml`) :

| Service | Port hôte | Image / build |
|---|---|---|
| `web` | 5173 → 80 | `infra/docker/web.Dockerfile` |
| `api` | 8000 | `infra/docker/api.Dockerfile` |
| `workers` | — | même image API, commande `arq …WorkerSettings` |
| `ml-inference` | 8100 | `infra/docker/ml-inference.Dockerfile` (GPU nvidia) |
| `postgres` | 5432 | `pgvector/pgvector:pg17` |
| `redis` | 6379 | `redis:7-alpine` |
| `searxng` | 8888 → 8080 | `searxng/searxng:latest` (**optionnel**) |

En compose, le `.env` fournit `POSTGRES_PASSWORD`, l'API pointe
automatiquement sur `postgres`, `redis` et `ml-inference` (variables injectées par
le compose), et la file de jobs bascule sur ARQ (via `HELIXRAG_REDIS_URL`).

> Le service `ml-inference` requiert le **NVIDIA Container Toolkit** sur l'hôte.
> Pour un compose sans GPU, retirer la section `deploy.resources` du service
> `ml-inference` (les endpoints tomberont en CPU, beaucoup plus lents).

Pour brancher la recherche web auto-hébergée : dans l'app, **Réglages → Recherche
web**, choisir **SearXNG** avec l'URL `http://searxng:8080` (depuis les conteneurs)
ou `http://localhost:8888` (depuis l'hôte).

---

## Schéma de base : `create_all` vs migrations

- **Hors `prod`** (`HELIXRAG_ENV` ≠ `prod`) : au démarrage, l'API crée les tables
  manquantes via `Base.metadata.create_all`. Pratique en dev, mais **cela n'ajoute
  pas les colonnes** d'une migration ultérieure sur une base **déjà existante**.
- **En `prod`** : le schéma est géré **exclusivement** par Alembic.

Appliquer les migrations manuellement (Postgres, ou pour rattraper une base SQLite
de dev) :

```powershell
cd apps\api
uv run alembic upgrade head
```

Migrations livrées : `0001_socle` → `0005_web_agentique` (+ `0006` pour les quotas).
Si une base SQLite de dev refuse une colonne récente, le plus simple reste de
**supprimer `data/helixrag.sqlite3`** et de laisser `create_all` recréer un schéma
à jour, ou de **passer sur Postgres**.

---

## Vérification

```powershell
.\scripts\verify.ps1     # ruff + mypy + pytest + eslint + tsc + vitest + build
```

Éval RAG de non-régression (citations résolues, chemin « aucune source ») :

```powershell
uv run python eval\run_eval.py --structural   # déterministe (CI)
uv run python eval\run_eval.py                # mode réel (API locale + Ollama requis)
```

Jeu de démo multi-formats (≥ 12 fichiers / ≥ 5 familles) :

```powershell
uv run python seed\generate_demo.py           # génère le corpus sur disque
```

`GET /api/v1/health` renvoie l'état des services (API, ML, file d'ingestion,
dernière synchro par source) — utile pour valider l'installation d'un coup d'œil.
