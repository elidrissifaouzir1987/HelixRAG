<!--
SYNC IMPACT REPORT
Version change: (template) → 1.0.0
Ratification: adoption initiale (2026-07-05), architecture Phase 0 validée par l'utilisateur
Modified principles: 7 principes rédigés depuis docs/architecture.md
Added sections: Core Principles (I–VII), Contraintes transverses, Flux de développement, Governance
Removed sections: none
Templates requiring updates:
  - .specify/templates/plan-template.md ✅ la porte "Constitution Check" référence ce fichier
Follow-up TODOs: none
-->

# HelixRAG Constitution

Plateforme RAG multimodale locale (nom produit : **Omniscia**). Ingestion universelle
(PDF, Office, images, audio, vidéo, code), connecteurs plugin, retrieval hybride corrélé
par graphe de connaissances, chat multi-LLM. Cible : labo personnel (Docker Compose,
1–5 utilisateurs, < 50 k documents), GPU RTX 5090 local. Les principes sont
**non négociables** et listés par **ordre de priorité décroissant**.

## Core Principles

### I. Local-first — la plateforme fonctionne sans aucune clé API (NON-NÉGOCIABLE)

L'ingestion, l'indexation et le retrieval complets DOIVENT fonctionner sans réseau
sortant : embeddings (BGE-M3), reranking (BGE-reranker-v2-m3), transcription
(faster-whisper), vision locale en repli. Les providers cloud (chat, enrichissement,
recherche web) sont des **opt-in configurés**, jamais des prérequis. Aucune télémétrie.
Les clés API sont chiffrées au repos (Fernet), write-only côté UI, jamais loguées.

### II. Toute réponse est citée et traçable (NON-NÉGOCIABLE)

Chaque affirmation d'une réponse chat référence ses sources (chunk → page/section/
timecode, origine `internal|web` distinguée). Une réponse sans source récupérable est
signalée comme telle. Chaque message persiste : modèle, coût, tokens, chunks candidats
et retenus. Pas de citation → pas de merge.

### III. Le contenu ingéré est une donnée, jamais une instruction (NON-NÉGOCIABLE)

Défense anti prompt-injection systématique : les contenus documentaires sont encapsulés
comme données inertes dans les prompts, jamais interpolés dans les prompts système ;
les outils agentiques valident leurs entrées côté serveur. Un document ne peut pas
déclencher d'action.

### IV. Postgres est la source de vérité unique

Métadonnées, vecteurs (pgvector), lexical (FTS), graphe (tables nodes/edges) vivent dans
PostgreSQL et sont mutés **dans la même transaction**. Tout accès passe par les
interfaces `VectorIndex`, `GraphStore`, `BlobStore`, `JobQueue` — aucune requête
directe au store depuis les routes ou les workers. Ajouter Qdrant/Neo4j/MinIO plus tard
= nouvelle implémentation d'interface, zéro refactor du pipeline.

### V. Extensibilité par contrat : IR unique et connecteurs plugin

Tout extracteur produit le **Document IR** ; tout l'aval (chunking, enrichissement,
indexation) ne connaît que l'IR. Les connecteurs implémentent le protocole `Connector`
(discover/fetch/changes/map_permissions) et s'enregistrent par entry points. Ajouter un
format ou une source ne modifie jamais le cœur.

### VI. Permissions par collections, filtrées au retrieval

Modèle v1 : RBAC (`admin`/`member`/`viewer`) + appartenance aux collections. **Toute**
requête de retrieval, de graphe ou de listing filtre par les collections de
l'utilisateur ; ce filtrage est couvert par des tests dédiés (un user hors collection ne
voit rien). Le hook `map_permissions()` prépare le durcissement ACL ultérieur.

### VII. Qualité vérifiée en continu

TDD sur la logique métier ; chaque feature livre ses tests (unitaires + intégration) et
l'éval RAG (recall, faithfulness, citation accuracy) ne doit pas régresser. Config
fail-fast validée au démarrage. `ruff + mypy strict` et `eslint + tsc` verts avant tout
commit de feature. UI : WCAG AA, design system tokens, pas de rendu template.

## Contraintes transverses

- **Stack** : FastAPI + ARQ + PostgreSQL 17 (pgvector) + Redis ; React 18 + TS + Vite +
  Tailwind + Radix/shadcn restylés ; uv workspace + npm ; service `ml-inference` GPU dédié.
- **Langues** : corpus et UI FR/EN ; embeddings multilingues.
- **Déploiement** : Docker Compose = référence ; les Dockerfiles prod et manifestes k8s
  de base arrivent en feature 006 (pas de Docker sur la machine de dev → tests natifs).
- **Secrets** : jamais en clair dans le dépôt ni les logs ; `.env` local non versionné,
  `.env.example` exhaustif.
- **Fichiers utilisateur réels** : jamais committés ; le seed de démo est synthétique.

## Flux de développement & portes qualité

1. Cycle Spec Kit par feature : `specify → clarify → plan → tasks → implement → analyze`.
2. Branche par feature (`00X-nom`), merge FF sur `main` local après vérification.
3. Porte de sortie d'une feature : tests verts (backend + frontend), lint/typecheck verts,
   rapport fait/reste-à-faire, éval RAG non régressée (dès 003).
4. Ordre des features : 001-socle → 002-ingestion → 003-retrieval-chat → 004-graphe →
   005-web-agentique → 006-admin-packaging.

## Governance

Cette constitution prime sur toute autre pratique. Amendement = commit dédié avec
justification et bump de version sémantique. `docs/architecture.md` (Phase 0 validée)
est le document d'architecture de référence ; en cas de conflit, la constitution
l'emporte, l'architecture est amendée.

**Version**: 1.0.0 | **Ratified**: 2026-07-05 | **Last Amended**: 2026-07-05
