# HelixRAG — Architecture

**Nom produit UI : Omniscia** · Nom de code / dépôt : HelixRAG
**Statut : LIVRÉ** — les six phases 001→006 sont implémentées et validées live.
Ce document conserve les **décisions d'origine (D1–D5)** telles qu'arbitrées en
Phase 0, suivies d'une section **« État final réel »** qui note les évolutions
constatées à la livraison. Date d'origine : 2026-07-05 · Mise à jour : 2026-07-06.

> **Lire d'abord** : la section [État final réel](#état-final-réel-évolutions-depuis-la-phase-0)
> décrit ce que fait réellement le produit livré ; les sections D1–D5 ci-dessous
> documentent les décisions et leur justification, telles que prises en Phase 0.

## Contexte validé (arbitrages utilisateur)

| Question | Décision |
|---|---|
| Environnement cible | **Local / labo perso** — Docker Compose sur la machine de dev (RTX 5090 disponible), 1–5 utilisateurs, < 50 k documents |
| Nom / emplacement | **HelixRAG** dans `C:\Users\elidr\Documents\Claude\HelixRAG`, « Omniscia » en nom produit affiché |
| Permissions | **Collections + RBAC simple** — visibilité par source/collection, hook `map_permissions()` réservé pour un durcissement ultérieur |
| Méthode | **Spec Kit** — ce document alimente la constitution puis les features 001+ |

Conséquences directes : pas de Keycloak (auth email/password + JWT, interface OIDC-ready),
Kubernetes/Helm relégué en fin de Phase 6 (manifestes de base seulement), dimensionnement
des bases pour ~50 k documents / ~2 M chunks, GPU local exploité pour Whisper, embeddings,
reranking et vision.

---

## 1. Décisions d'origine (D1–D5)

> Section **conservée telle qu'à la Phase 0** (trace des arbitrages). Chaque
> décision est présentée avec options et recommandation. Les évolutions constatées
> à la livraison sont notées dans [État final réel](#état-final-réel-évolutions-depuis-la-phase-0).

### D1 — Stack de données : best-of-breed vs Postgres-centrique

| | Option A — Prompt tel quel | Option B — Postgres-centrique ★ | Option C — Hybride |
|---|---|---|---|
| Composants | Postgres + Qdrant + Neo4j + MinIO + Redis | **Postgres (pgvector + FTS) + Redis**, fichiers sur volume disque | Postgres + Qdrant + Redis |
| Conteneurs infra | 5 | **2** | 3 |
| Vecteurs | Qdrant | pgvector 0.8 (HNSW) | Qdrant |
| Lexical (BM25) | Qdrant sparse ou Postgres | Postgres FTS (`tsvector` + `ts_rank_cd`) | Postgres FTS |
| Graphe | Neo4j (Cypher) | Tables `graph_nodes` / `graph_edges` + CTE récursives | idem B |
| Fichiers bruts | MinIO (S3) | Volume disque via abstraction `BlobStore` | idem B |

**Recommandation : Option B.** Justification :

- À 2 M chunks, pgvector HNSW répond en < 50 ms ; Qdrant n'apporte un gain qu'au-delà de
  ~10 M vecteurs ou en multi-tenant lourd. Le prompt lui-même sanctionne pgvector
  (« Qdrant recommandé, sinon pgvector »).
- **Cohérence transactionnelle** : chunk, métadonnées, vecteur et entrée graphe vivent dans
  la même transaction Postgres — zéro drift de synchronisation entre 3 bases, un seul backup.
- Les requêtes de corrélation visées (chronologies, contradictions, cartographie d'entités)
  sont des traversées à 1–3 sauts : des CTE récursives sur une table d'arêtes indexée les
  couvrent largement (« Neo4j **ou équivalent léger** » dans le prompt). La visualisation
  force-directed du frontend consomme une API JSON, indifférente au store.
- Sur une machine 32 Go de RAM qui fait aussi tourner Ollama, économiser la JVM Neo4j
  (~1 Go) et deux services n'est pas cosmétique.
- **Portes de sortie prévues** : accès vecteurs derrière `VectorIndex`, graphe derrière
  `GraphStore`, fichiers derrière `BlobStore` (interfaces Python). Migrer vers
  Qdrant/Neo4j/MinIO = implémenter une interface, pas refactorer le pipeline.

### D2 — Modèles ML : local-first sur RTX 5090

| Fonction | Défaut (local, GPU) | Alternative API (opt-in par config) |
|---|---|---|
| Embeddings texte (FR/EN) | **BGE-M3** (dense 1024d, multilingue) | OpenAI `text-embedding-3-large`, Voyage |
| Embeddings code | BGE-M3 (couvre le code correctement) | Voyage `voyage-code-3` |
| Embeddings image | **SigLIP 2** (CLIP-like) | — |
| Reranker | **BGE-reranker-v2-m3** (cross-encoder) | Cohere Rerank |
| Transcription | **faster-whisper large-v3** + diarisation `pyannote` | API OpenAI Whisper |
| Vision / captioning | LLM provider actif (Claude/GPT/Gemini vision) | modèle local Qwen-VL via Ollama |
| Enrichissement ingestion | LLM « économique » configurable (défaut : Haiku ou modèle Ollama) | n'importe quel provider |

**Recommandation** : tout le pipeline d'ingestion fonctionne **sans aucune clé API**
(local-first, cohérent avec tes projets Helix) ; les clés ne sont requises que pour le chat
avec des modèles cloud et l'enrichissement LLM si on le pointe vers un provider cloud.
Un service `ml-inference` dédié (conteneur FastAPI + GPU) héberge embeddings/reranker/
Whisper/SigLIP pour ne pas charger les modèles dans les workers.

### D3 — File de tâches : ARQ vs Celery

**Recommandation : ARQ** (async natif, s'aligne avec FastAPI, footprint minimal, retries +
cron intégrés). Celery est plus riche (canvas, routing complexe) mais surdimensionné ici et
apporte une seconde stack de concurrence (prefork) à maintenir. Abstraction fine
`JobQueue` pour ne pas verrouiller.

### D4 — Recherche web

**Recommandation : double provider** — interface `WebSearchProvider` avec deux
implémentations livrées : **SearXNG auto-hébergé** (conteneur optionnel du compose, zéro
clé, cohérent local-first) et **Brave Search API** (meilleure qualité, clé gratuite
2 000 req/mois). Fetch des pages via `trafilatura` (extraction article propre).

### D5 — Auth

**Recommandation** : email/password (argon2) + JWT access/refresh, RBAC 3 rôles
(`admin`, `member`, `viewer`), le tout derrière une interface `AuthProvider` dont une
implémentation OIDC pourra être ajoutée sans toucher aux routes. Pas de Keycloak en labo.

---

## 2. Vue d'ensemble du système

```mermaid
flowchart LR
    subgraph Sources
        UP[Upload manuel]
        FS[Dossier surveillé]
        GIT[Git]
        GD[Google Drive]
        SP[SharePoint]
        CF[Confluence]
        WEB[Crawler web / RSS]
    end

    subgraph Ingestion["apps/workers (ARQ)"]
        CONN[Connecteurs plugin] --> EXTR[Extracteurs par type]
        EXTR --> IR[Document IR normalisé]
        IR --> CHK[Chunking sémantique]
        CHK --> ENR[Enrichissement LLM<br/>résumé · entités · thèmes · HyDE]
        ENR --> DED[Déduplication]
        DED --> IDX[Indexation]
    end

    subgraph Data["Postgres + Redis + BlobStore"]
        PG[(PostgreSQL<br/>métadonnées · pgvector · FTS · graphe)]
        RD[(Redis<br/>files · cache)]
        BL[(BlobStore<br/>fichiers bruts + dérivés)]
    end

    subgraph ML["ml-inference (GPU)"]
        EMB[BGE-M3 / SigLIP]
        RER[BGE-reranker]
        WSP[faster-whisper]
    end

    subgraph API["apps/api (FastAPI)"]
        RET[Moteur retrieval<br/>hybride + graphe + rerank]
        AGT[Agent web search]
        LLM[Routeur LLM<br/>Claude · GPT · Gemini · Ollama]
        SSE[Chat SSE]
    end

    WUI[apps/web<br/>React + TS] <--> API
    Sources --> CONN
    IDX --> PG
    IDX --> ML
    Ingestion <--> RD
    Ingestion --> BL
    RET <--> PG
    RET <--> ML
    AGT --> WEBX[SearXNG / Brave]
    SSE --> LLM
```

Sept conteneurs en dev : `web`, `api`, `workers`, `ml-inference`, `postgres`, `redis`,
`searxng` (optionnel). Un seul `docker compose up` démarre tout.

## 3. Monorepo

```
HelixRAG/
├── apps/
│   ├── web/                  # React 18 + TS + Vite + Tailwind + shadcn (restylé)
│   ├── api/                  # FastAPI : routes, SSE, auth, OpenAPI
│   ├── workers/              # ARQ : ingestion, syncs, enrichissement
│   └── ml-inference/         # FastAPI GPU : embeddings, rerank, whisper, vision
├── packages/
│   ├── core/                 # Python partagé : domaine, pipeline, connecteurs,
│   │                         #   retrieval, llm-router, stores (interfaces + impl)
│   └── shared-types/         # Types TS générés depuis OpenAPI (openapi-typescript)
├── infra/
│   ├── compose/              # docker-compose.dev.yml / prod.yml, .env.example
│   ├── docker/               # Dockerfiles multi-stage
│   └── k8s/                  # Manifestes/Helm de base (Phase 6)
├── eval/                     # Jeu d'évaluation RAG + runner de métriques
├── seed/                     # Démo : documents multi-formats + script de seed
├── docs/                     # architecture.md, guides, diagrammes
└── specs/                    # Spec Kit (001-socle, 002-ingestion, …)
```

Python : **uv workspace** (apps/api, apps/workers, apps/ml-inference dépendent de
`packages/core`). Frontend : pnpm. Lint/format : ruff + mypy strict côté Python,
eslint + prettier + tsc côté TS.

## 4. Modèle de données (Postgres)

Schéma simplifié — les colonnes d'audit (`created_at`, `updated_at`) sont partout.

```mermaid
erDiagram
    users ||--o{ conversations : owns
    users }o--o{ collections : "member of (collection_members)"
    collections ||--o{ sources : contains
    sources ||--o{ source_runs : "sync history"
    sources ||--o{ documents : produces
    documents ||--o{ document_versions : versions
    documents ||--o{ document_locations : "found at"
    document_versions ||--o{ chunks : "split into"
    chunks }o--o{ entities : "mentions (chunk_entities)"
    entities ||--o{ graph_edges : "subject/object"
    documents ||--o{ graph_edges : "subject/object"
    conversations ||--o{ messages : contains
    messages ||--o{ citations : cites
    citations }o--|| chunks : references
```

Points structurants :

- **`documents`** porte l'identité canonique : `content_hash` (SHA-256 du contenu
  normalisé) assure la **déduplication inter-sources** ; le même fichier vu sur Drive et
  SharePoint = 1 document, n lignes `document_locations` (source, chemin, URL, perms).
- **`document_versions`** : chaque re-sync qui change le hash crée une version ;
  les chunks pointent la version ; l'historique reste consultable ; seule la dernière
  version est marquée `is_current` et servie au retrieval.
- **`chunks`** : `text`, `embedding vector(1024)`, `tsv tsvector` (index GIN),
  `meta jsonb` (page, section, timecode début/fin, langue, chemin de titre, type
  `text|table|code|image|av`), `summary`, `hypothetical_questions text[]`. Index HNSW
  sur `embedding`.
- **Graphe** : `graph_nodes` (id, kind `entity|document`, ref_id) et `graph_edges`
  (src, dst, `relation` ∈ mentions/écrit_par/dépend_de/versionne/contredit/complète/
  co_occurre, `weight`, `evidence_chunk_id`). Les nœuds entité référencent `entities`
  (nom canonique + alias + type personne/orga/projet/techno/date-événement).
- **Permissions (modèle collections)** : `collection_members(user_id, collection_id,
  role)`. Toute requête retrieval filtre `chunks → documents → sources → collections`
  par les collections de l'utilisateur (jointure systématique, testée).
- **Chat** : `conversations` (titre, dossier/projet, modèle courant, scope =
  liste de collections), `messages` (rôle, contenu, modèle utilisé, coût, tokens),
  `citations` (message, chunk, score, extrait surligné, origine `internal|web`).
- **Admin/observabilité** : `llm_credentials` (provider, clé chiffrée Fernet),
  `audit_log`, `usage_metrics`, `ingest_jobs` (état, erreurs, progression).

## 5. Pipeline d'ingestion

### 5.1 IR — la pièce maîtresse

Chaque extracteur produit un **Document IR** unique (Pydantic) :

```
DocumentIR
├── metadata (titre, auteur, dates, langue, source, mime, exif…)
└── blocks: list[Block]
     Block = Heading | Paragraph | Table | CodeBlock | Image(caption, ocr)
           | Transcript(segments[{t0, t1, speaker, text}]) | PageBreak
     chaque Block porte: page?, section_path[], timecode?
```

Tout l'aval (chunking, enrichissement, indexation) ne connaît que l'IR — ajouter un
format = écrire un extracteur, rien d'autre.

### 5.2 Extracteurs

| Type | Outils | Spécificités |
|---|---|---|
| PDF | **docling** (texte natif, structure, tableaux) + OCR fallback via docling/RapidOCR si densité texte < seuil | pages, sections, tableaux → blocks `Table` |
| DOCX/PPTX/XLSX | docling + `python-pptx` pour notes présentateur | alt-text images, métadonnées auteur/dates |
| Markdown/texte | parseur natif | structure de titres |
| Images | SigLIP embedding + OCR + captioning vision LLM + EXIF | caption stockée comme texte du chunk |
| Audio | faster-whisper + pyannote (diarisation) | segments horodatés + locuteurs |
| Vidéo | ffmpeg → piste audio (→ pipeline audio) + keyframes par scène (détection de coupes) → captioning vision | chaque chunk porte `timecode` pour deep-link |
| Code (Git) | tree-sitter : chunk par fonction/classe/module | README/commits/issues indexés comme docs |

### 5.3 Chunking, enrichissement, dédup

- **Chunking structurel** : découpe aux frontières de l'IR (sections, fonctions,
  segments de transcript regroupés par fenêtre temporelle), cible 300–800 tokens,
  overlap configurable (défaut 15 %), jamais de coupe au milieu d'un tableau ou d'un
  bloc de code ; le `section_path` complet est préfixé au texte embeddé (contexte).
- **Enrichissement LLM** (batch, modèle économique configurable) : résumé 1–2 phrases,
  entités nommées typées, thème(s), 2–3 questions hypothétiques. Chaque champ enrichi
  est **optionnel** : si aucun LLM configuré, l'ingestion aboutit quand même (dégradé).
- **Dédup** : exact par `content_hash` document ; near-dup chunk par similarité
  cosinus > 0,97 dans la même collection → chunk marqué `duplicate_of`, exclu du
  retrieval mais traçable.
- Extraction d'entités → upsert `entities` (résolution par nom normalisé + alias),
  arêtes `mentions`, `co_occurre` (entités partageant un chunk), `écrit_par`
  (métadonnée auteur), `versionne` (versions successives).

## 6. Connecteurs (plugin)

```python
class Connector(Protocol):
    slug: str                                   # "git", "gdrive", …
    config_schema: type[BaseModel]              # rendu auto du formulaire admin
    async def discover(self) -> AsyncIterator[RemoteItem]      # listing complet
    async def fetch(self, item: RemoteItem) -> RawPayload      # contenu + méta
    async def changes(self, cursor: str | None) -> ChangeSet   # delta incrémental
    def map_permissions(self, item: RemoteItem) -> PermissionHint  # hook (v1: collection)
```

Enregistrement par **entry points** Python (`helixrag.connectors`) → un connecteur tiers
est un package pip, découvert sans modifier le cœur. Sync : planification cron par source
(ARQ cron), `source_runs` journalise chaque run (volumétrie, erreurs, durée) — consommé
par la console admin. Ordre de livraison : upload + dossier surveillé + **Git** +
**Google Drive** (Phase 2), SharePoint + Confluence + crawler/RSS (Phase 5).

## 7. Retrieval & corrélation

```mermaid
flowchart LR
    Q[Question] --> RW[Réécriture / décomposition LLM]
    RW --> V[pgvector top-60]
    RW --> B[FTS BM25 top-60]
    V --> RRF[Fusion RRF]
    B --> RRF
    RRF --> GX[Expansion graphe<br/>voisins 1-2 sauts des top docs]
    GX --> RR[Rerank cross-encoder top-40 → 8-12]
    RR --> CG{Confiance ?}
    CG -- OK --> CTX[Assemblage contexte + citations]
    CG -- faible / info récente --> WS[Recherche web] --> CTX
    CTX --> LLMA[LLM choisi] --> REP[Réponse streamée + citations internes/web]
```

- **Confiance** = score rerank max + couverture de la question (jugée par le LLM de
  réécriture) ; sous le seuil (configurable) → recherche web automatique, sinon bouton
  « Étendre au web » côté UI. Origines toujours distinguées dans les citations.
- **Citations obligatoires** : chaque affirmation référence `[n]` → `citations`
  (chunk, page/section/timecode, extrait). L'UI ouvre le viewer intégré sur le passage
  surligné (PDF.js page+highlight, transcript scrollé au timecode, code à la ligne).
- **Requêtes de corrélation dédiées** (endpoints graphe, exposées aussi comme *outils*
  au LLM en mode recherche approfondie) :
  - `timeline(entity)` — chronologie des documents/événements liés à une entité ;
  - `contradictions(document)` — chunks fortement similaires sémantiquement avec
    polarité opposée (détection par LLM sur paires candidates, arête `contredit`
    matérialisée) ;
  - `entity_map(entity)` — sous-graphe de voisinage ;
  - `related(document)` — documents liés (entités partagées, versions, citations).
- **Mode recherche approfondie** : boucle agentique (plan visible → retrievals itératifs
  → synthèse avec bibliographie), plafonnée en itérations/coût.

## 8. Routeur LLM & chat

- Interface `LLMProvider` (complete, stream, count_tokens, vision?) — implémentations :
  **Anthropic, OpenAI, Gemini, Ollama, OpenAI-compatible générique**. Catalogue de
  modèles avec métadonnées coût/vitesse/qualité affichées dans le sélecteur.
- Clés API : saisies en admin, **chiffrées Fernet au repos** (clé maître dans `.env`),
  write-only côté UI (jamais relues en clair).
- **SSE** pour le streaming (réponse + événements `citation`, `plan_step`, `usage`).
  Modèle changeable en cours de conversation (stocké par message).
- Conversations persistées, dossiers/projets, **scope par collections**, suggestions de
  follow-up, régénération, **mode duel** (même question, deux modèles côte à côte, deux
  streams SSE parallèles).

## 9. Frontend

- **Stack** : React 18 + TypeScript + Vite, Tailwind + Radix/shadcn restylés, TanStack
  Query (serveur), Zustand (UI), `react-force-graph` (WebGL) pour le graphe, PDF.js pour
  le viewer, `react-markdown` + Shiki + KaTeX pour le rendu riche.
- **Design system** : tokens CSS (couleurs OKLCH, typo Inter + JetBrains Mono, échelle
  d'espacement 4 px, rayons, ombres, durées 150–250 ms), clair/sombre, WCAG AA,
  skeletons, empty states illustrés, toasts. Direction visuelle travaillée avec
  `/frontend-design` + audit `/impeccable` en fin de phase UI (comme F023).
- **Écrans** : Chat 3 zones (sidebar / fil / panneau sources rétractable temps réel),
  Bibliothèque (filtres type/source/date/tags/entités + prévisualisation universelle),
  Graphe interactif (zoom, filtres, clic → documents), Connecteurs & file d'ingestion
  (progression temps réel via SSE), Administration (users/RBAC, clés LLM, quotas,
  analytics), Onboarding guidé premier lancement.

## 10. Sécurité & observabilité

- **Prompt injection** : contenu ingéré = données. Chunks systématiquement encapsulés
  dans des balises de données avec consigne système explicite de non-exécution ;
  aucune interpolation de contenu document dans les prompts système ; les outils
  agentiques (web, graphe) ont des schémas d'entrée stricts validés côté serveur.
- Secrets chiffrés (Fernet), rate limiting (slowapi, par user et par IP), CORS strict,
  `audit_log` (auth, admin, apply de connecteurs, accès documents).
- **Traçabilité complète d'une réponse** : `messages` conserve modèle, coût, tokens,
  et l'ensemble des chunks candidats/retenus (debug retrieval en admin).
- Logs structurés (structlog JSON), OpenTelemetry (traces API→workers→ML), page santé
  (état des services, profondeur de file, dernière sync par source).
- Config **fail-fast** : `pydantic-settings` valide tout au démarrage, messages d'erreur
  explicites, `.env.example` exhaustif commenté.

## 11. Tests & évaluation

- **Unitaires** : chunking (frontières, overlap, tableaux/code intacts), dédup,
  filtrage permissions (cas critiques : user hors collection ne voit rien), routeur LLM
  (mocks), extracteurs sur fixtures réelles anonymisées.
- **Intégration** : compose de test (Postgres+Redis réels), pipeline ingestion→retrieval
  end-to-end sur le jeu de seed, contrats API (schemathesis sur l'OpenAPI).
- **Éval RAG** (`eval/`) : ~40 paires question/réponse attendue + sources attendues sur
  le corpus de démo ; métriques **context recall**, **faithfulness** (LLM-judge),
  **citation accuracy** ; runner CLI + rapport markdown ; exécuté en CI sur un
  sous-ensemble avec Ollama.
- **CI GitHub Actions** : lint + typecheck + tests unitaires (rapides) sur chaque push ;
  intégration + build images multi-stage + scan Trivy sur main.

## 12. Phasage (features Spec Kit)

| Feature | Contenu | = Phase du prompt |
|---|---|---|
| **001-socle** | Monorepo, compose dev, Postgres/Redis, auth JWT+RBAC, squelette FastAPI + OpenAPI, shell React + design system, CI lint/test | Phase 1 |
| **002-ingestion** | IR, extracteurs (PDF/Office/MD/image/audio/vidéo/code), chunking, enrichissement, dédup, ml-inference, connecteurs upload + dossier + Git + Google Drive, écran Connecteurs + Bibliothèque v1 | Phase 2 |
| **003-retrieval-chat** | Recherche hybride RRF + rerank, citations + viewer surligné, routeur LLM 5 providers, chat SSE complet, mode duel | Phase 3 |
| **004-graphe** | Entités/arêtes complètes, requêtes de corrélation, visualisation interactive, mode recherche approfondie | Phase 4 |
| **005-web-agentique** | Confiance + recherche web (SearXNG/Brave), fusion citée, connecteurs SharePoint/Confluence/crawler/RSS | Phase 5 |
| **006-admin-packaging** | Admin complet, analytics, onboarding, éval RAG, seed démo, docs finales, images prod, k8s de base | Phase 6 |

Chaque feature suit le cycle Spec Kit (`specify → clarify → plan → tasks → implement →
analyze`), tests à chaque étape, rapport fait/reste-à-faire en fin de feature.

---

## Récapitulatif des décisions d'origine

1. **D1** stack Postgres-centrique (B).
2. **D2** ML local-first sur GPU avec service `ml-inference` dédié.
3. **D3** ARQ pour les workers.
4. **D4** SearXNG + Brave pour le web.
5. **D5** Auth JWT maison OIDC-ready, sans Keycloak.
6. Phasage 001→006 ci-dessus.

Toutes retenues. La section suivante note les évolutions d'implémentation.

---

## État final réel (évolutions depuis la Phase 0)

Les décisions D1–D5 ont toutes été retenues ; l'implémentation a affiné plusieurs
points. Sources de vérité : `specs/002…005/rapport-final.md`.

### Données & retrieval (D1)

- **`SearchBackend` à deux implémentations**, et non « pgvector seul » : un backend
  **SQLite natif** (dev, zéro service) et un backend **Postgres/pgvector** (CI +
  compose + prod) derrière la même interface. Le dev tourne sans Postgres ; le
  passage à pgvector est un changement de `HELIXRAG_DATABASE_URL`.
- Fusion **RRF** (vecteur + FTS) → **expansion graphe** (voisins 1–2 sauts) →
  **rerank cross-encoder** GPU → **seuil de confiance**. Les **citations sont
  construites côté serveur** : un `[n]` non résolu est laissé en texte brut (jamais
  inventé).
- **Migrations Alembic** `0001`→`0006`. Hors `prod`, `Base.metadata.create_all`
  crée les tables manquantes au démarrage mais **n'ajoute pas** les colonnes d'une
  migration ultérieure sur une base existante (gotcha documenté dans le README et
  `installation.md`). En `prod`, schéma géré **exclusivement** par Alembic.

### File de tâches (D3)

- Deux implémentations derrière `JobQueue` : **`LocalJobQueue`** (dev natif :
  l'ingestion s'exécute dans le process API, avec reprise sur redémarrage) et
  **ARQ** (compose/prod, quand `HELIXRAG_REDIS_URL` est défini). La bascule est
  automatique.

### ML (D2)

- Service `ml-inference` séparé (projet uv **indépendant**, torch cu128), endpoints
  livrés : `/embed/text`, **`/rerank`**, `/embed/image`, `/transcribe`, `/ocr`,
  **`/extract/document`** (docling → `DocumentIR`). Chargement paresseux,
  **~11 Go de VRAM tout chargé** (mesuré RTX 5090). Mode hors-ligne strict via
  `HF_HUB_OFFLINE=1` / `TRANSFORMERS_OFFLINE=1`. Diarisation `pyannote` optionnelle
  (gated).

### Chat, graphe, web (D2/D4)

- **Chat SSE** complet (interruption propre, verrou 409), **duel** de modèles,
  titres auto, suggestions, historique borné, **traces admin** (chunks
  candidats/retenus, coût, tokens).
- **Graphe** : entités/arêtes typées, requêtes `timeline` / `contradictions` /
  `entity_map` / `related`, visualisation force-directed, **recherche approfondie**
  (deep search) agentique à plan visible.
- **Web opt-in** : déclencheur = **corpus vide** (par défaut) ou consentement
  explicite (`force_web`) ; une question couverte par le corpus ne sort jamais sur
  le web ; citations web distinctes des internes. SearXNG (compose) + Brave.
- **8 connecteurs** livrés (D1 prévoyait la liste ; tous implémentés) : `upload`,
  `folder`, `git`, `gdrive`, `crawler`, `rss`, `sharepoint`, `confluence`.

### Administration & quotas (006)

- Tableau de bord d'usage (volumes, **coût par fournisseur/modèle**, taux « aucune
  source », top documents cités, santé), **quotas mensuels de coût par utilisateur**
  (`users.monthly_cost_quota_usd`, migration `0006`) : dépassement → refus `402` des
  modèles payants, **modèles locaux (coût 0) jamais bloqués**. Onboarding guidé +
  jeu de démo. Aucune table nouvelle hors le champ quota — les statistiques sont des
  **agrégats calculés à la demande** sur les tables existantes.

### Déploiement

- Images prod multi-stage (`infra/docker/*`), compose 7 services
  (`infra/compose/docker-compose.dev.yml`), **manifestes Kubernetes de base**
  commentés (`infra/k8s/`, migrations Alembic en **initContainer**, GPU sur
  `ml-inference`). Pas de chart Helm (noté comme extension).
