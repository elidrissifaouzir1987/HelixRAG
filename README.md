# Omniscia (HelixRAG)

**Plateforme RAG multimodale locale, local-first.** Ingérez toute forme de
connaissance (PDF, bureautique, images, audio, vidéo, code), corrélez-la via un
graphe de connaissances, et interrogez-la dans un chat multi-modèle **avec
citations obligatoires** — le tout sur votre machine, **sans aucune clé API pour
ingérer, chercher et discuter avec un modèle local**.

> Nom produit affiché : **Omniscia**. Nom de code / dépôt : **HelixRAG**.

---

## Ce que fait Omniscia aujourd'hui

Les six phases du produit sont livrées et démontrées en conditions réelles
(RTX 5090, Ollama, zéro clé API) — voir les `specs/00X-*/rapport-final.md`.

- **Ingestion multimodale — 7 familles, 15 formats.** Un lot mixte (PDF natifs et
  scannés OCR, DOCX/PPTX/XLSX, Markdown/texte, images, audio, vidéo, code Git) est
  normalisé en une représentation intermédiaire unique (`DocumentIR`), découpé,
  enrichi puis indexé transactionnellement. Prouvé : 20 fichiers / 7 familles →
  32/32 jobs ingérés, chaque passage ancré à sa page / son timecode / sa ligne.
- **Chat cité multi-modèle.** Recherche hybride (vecteur pgvector + lexical FTS,
  fusion RRF), expansion par le graphe, reranking cross-encoder GPU, seuil de
  confiance. Réponses streamées (SSE) avec **citations construites côté serveur**
  (`[n]` inconnu = texte brut, jamais inventé). Cinq fournisseurs : **Anthropic,
  OpenAI, Gemini, Ollama, OpenAI-compatible générique**. Mode **duel** (deux
  modèles côte à côte).
- **Graphe, corrélations, contradictions.** Entités typées et arêtes extraites du
  corpus (343 nœuds / 524 arêtes sur le corpus réel), requêtes de corrélation
  (`timeline`, `contradictions`, `entity_map`, `related`) et visualisation
  interactive.
- **Recherche approfondie (deep search).** Boucle agentique à plan visible qui
  enchaîne des retrievals itératifs puis synthétise avec bibliographie (ex. relève
  d'elle-même deux dates contradictoires en 6,2 s).
- **Bascule web opt-in.** Sur corpus vide (ou consentement explicite « Étendre au
  web »), l'agent interroge le web (SearXNG auto-hébergé ou Brave), extrait les
  pages réelles et **fusionne des citations web distinctes des internes**. Une
  question interne ne déclenche **jamais** de sortie web.
- **Administration.** Tableau de bord d'usage (volumes, coût par fournisseur/modèle,
  taux « aucune source », top documents cités), **quotas mensuels de coût par
  utilisateur** (les modèles locaux comptent 0 et ne sont jamais bloqués),
  onboarding guidé au premier lancement, jeu de démo en un clic.
- **8 connecteurs plugin** (protocole `discover`/`fetch`/`changes`/`map_permissions`,
  découverts par entry points) : `upload`, `folder`, `git`, `gdrive` — puis
  `crawler`, `rss`, `sharepoint`, `confluence`.

### Limites connues (honnêteté)

- **Diarisation audio** (locuteurs) : nécessite les poids `pyannote` (gated,
  licence HF gratuite à accepter). Sans eux, la transcription fonctionne, sans
  séparation des locuteurs.
- **Google Drive / SharePoint / Confluence** : connecteurs complets et testés
  (mocks exhaustifs), validation *live* en attente d'un compte de test réel.
- **SearXNG / Brave live** : toute la chaîne aval (fetch, extraction, fusion,
  citations) est prouvée ; brancher une instance SearXNG (compose fourni) ou une
  clé Brave pour un moteur tiers réel.
- **Base SQLite de dev** : `create_all` crée les tables mais **ne migre pas** les
  colonnes ajoutées après coup — voir [Dépannage](#dépannage).

---

## Captures d'écran

> À réaliser manuellement (l'environnement de capture headless n'est pas fiable
> pour ces vues WebGL/PDF.js). Remplacer chaque placeholder ci-dessous.

- [ ] **Chat cité** — fil de conversation avec réponse streamée et panneau Sources
      (extraits `[1][2]`, viewer PDF/transcript ancré).
- [ ] **Graphe constellation** — visualisation force-directed des entités/arêtes,
      filtres par type.
- [ ] **Administration** — tableau de bord (volumes, coût par modèle, santé,
      quotas).

---

## Prérequis

- **Python 3.13** + [uv](https://docs.astral.sh/uv/) · **Node 24** + npm
- Pour l'ingestion ML locale : **GPU NVIDIA** (le service `ml-inference` charge
  torch CUDA ; ~11 Go de VRAM tout chargé, mesuré sur RTX 5090).
- Docker (optionnel — mode compose ; le dev natif fonctionne sans).
- Ollama (optionnel — chat/enrichissement 100 % local).

Guides détaillés : **[docs/installation.md](docs/installation.md)** ·
**[docs/administration.md](docs/administration.md)** ·
**[docs/connecteurs.md](docs/connecteurs.md)** ·
**[docs/architecture.md](docs/architecture.md)**.

---

## Installation native (Windows, dev)

### Démarrage en un clic (installation déjà faite)

Double-cliquer **`Omniscia.cmd`** à la racine — ou :

```powershell
.\scripts\start.ps1        # tout démarrer + ouvrir le navigateur
.\scripts\stop.ps1         # tout arrêter (Ollama non touché)
```

Le script lance ml-inference (:8100), l'API (:8000) et le web (:5173) chacun dans
sa fenêtre (logs visibles), attend leurs healthchecks, signale si Ollama manque,
réutilise tout service déjà actif, puis ouvre http://localhost:5173.

### Installation pas à pas (premier setup)

```powershell
# 1. Backend (workspace uv : packages/core + apps/api + apps/workers)
uv sync

# 2. Configuration : copier l'exemple à la racine et le renseigner
copy .env.example .env
#   → au minimum HELIXRAG_JWT_SECRET, HELIXRAG_ADMIN_EMAIL/PASSWORD,
#     et HELIXRAG_FERNET_KEY (voir docs/installation.md) pour stocker des secrets.

# 3. Service ML (GPU) — projet uv INDÉPENDANT (torch cu128)
cd apps\ml-inference
uv sync
uv run uvicorn helixrag_ml.main:app --port 8100
#   Après le PREMIER téléchargement des modèles, relancer avec le mode hors-ligne
#   pour zéro connexion sortante : $env:HF_HUB_OFFLINE=1 ; $env:TRANSFORMERS_OFFLINE=1

# 4. API (dans un autre terminal, à la racine)
uv run --package helixrag-api uvicorn helixrag_api.asgi:app --reload --port 8000

# 5. Frontend (dans un autre terminal)
cd apps\web
npm install
npm run dev                               # http://localhost:5173
```

Raccourci : **`.\scripts\dev.ps1`** démarre l'API (8000) + le web (5173) en un
appel (le service ML reste à lancer à part).

- API docs (OpenAPI) : http://localhost:8000/api/docs
- Santé : http://localhost:8000/api/v1/health

---

## Installation Docker (compose)

```bash
cp .env.example .env      # renseigner POSTGRES_PASSWORD, HELIXRAG_JWT_SECRET, HELIXRAG_FERNET_KEY…
docker compose -f infra/compose/docker-compose.dev.yml up
```

Sept services : `web` (5173), `api` (8000), `workers` (ARQ), `ml-inference`
(8100, GPU), `postgres` (pgvector, 5432), `redis` (6379) et **`searxng`**
(8888, **optionnel** — recherche web auto-hébergée). En compose, `HELIXRAG_REDIS_URL`
bascule automatiquement la file de jobs de la `LocalJobQueue` vers ARQ.

> Le service `ml-inference` requiert le NVIDIA Container Toolkit (accès GPU).

---

## Premier lancement

1. **Bootstrap admin.** Au démarrage, l'API crée le compte administrateur défini par
   `HELIXRAG_ADMIN_EMAIL` / `HELIXRAG_ADMIN_PASSWORD` du `.env`. Connectez-vous avec.
2. **Onboarding guidé.** Corpus vide → un parcours en 3 étapes s'affiche : créer une
   collection et y déposer des documents (ou **« Charger le jeu de démo »** en un
   clic, admin), suivre l'ingestion, poser la première question suggérée.
3. **Seed de démo.** Sans clic dans l'UI, l'admin peut charger le corpus de
   démonstration synthétique multi-formats côté serveur (bouton d'onboarding ou
   endpoint `POST /api/v1/demo/seed`) — cohérent avec l'éval RAG (`eval/run_eval.py`).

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

Générer le jeu de démo multi-formats sur disque :

```powershell
uv run python seed\generate_demo.py           # ou bouton d'onboarding / POST /api/v1/demo/seed
```

---

## Dépannage

- **Ports occupés** : 8000 (API), 5173 (web), 8100 (ML), 5432 (postgres),
  6379 (redis), 8888 (searxng). Libérez-les ou adaptez les `--port` / le mappage
  compose.
- **Modèles gated (`pyannote`)** : la diarisation est optionnelle et nécessite
  d'accepter la licence sur Hugging Face puis `HF_TOKEN`. Sans cela, la
  transcription répond `diarized: false` — jamais d'erreur.
- **`create_all` vs migrations (gotcha SQLite de dev)** : hors `prod`, l'API crée
  les tables manquantes via `Base.metadata.create_all` au démarrage, mais **elle
  n'ajoute pas les colonnes** introduites par une migration ultérieure sur une base
  existante. Après une mise à jour qui ajoute des colonnes : soit **réinitialisez la
  base de dev** (`data/helixrag.sqlite3`), soit **passez sur Postgres** et appliquez
  les migrations Alembic (`cd apps/api ; uv run alembic upgrade head`). En `prod`,
  le schéma est géré **exclusivement** par Alembic (initContainer en k8s).
- **ML lent au premier appel** : les modèles se téléchargent depuis Hugging Face au
  premier appel de chaque endpoint (~11 Go au total), puis sont servis du cache.
- **Chat sans réponse « aucune source »** : c'est le comportement attendu quand le
  corpus ne couvre pas la question (pas d'appel LLM → pas d'hallucination). Activez
  la bascule web si besoin.

---

## Structure du dépôt

```
apps/       api (FastAPI + SSE) · workers (ARQ) · web (React/Vite/TS) · ml-inference (GPU)
packages/   core (domaine, pipeline, connecteurs, retrieval, llm-router, stores)
infra/      compose · docker (Dockerfiles) · k8s (manifestes de déploiement)
seed/       générateur du jeu de démo (generate_demo.py)
eval/       éval RAG (dataset.jsonl, run_eval.py)
examples/   connecteur d'exemple copiable (voir docs/connecteurs.md)
docs/       installation · administration · connecteurs · architecture
specs/      features Spec Kit 001→006 (+ rapport-final.md par feature)
```

---

## Licence & sécurité

Contenu ingéré = **données** (jamais des instructions) : chunks encapsulés,
schémas d'outils stricts, secrets chiffrés (Fernet), `audit_log`, rate limiting,
CORS strict. Voir [docs/architecture.md](docs/architecture.md) § Sécurité.
