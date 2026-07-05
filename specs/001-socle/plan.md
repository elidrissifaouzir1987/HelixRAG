# Implementation Plan: Socle de la plateforme (Omniscia)

**Branch**: `001-socle` | **Date**: 2026-07-05 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-socle/spec.md`

## Summary

Poser le socle exécutable de la plateforme : monorepo (uv workspace + npm),
environnement dev reproductible (compose livré, vérification native), authentification
email/password + JWT (access 15 min / refresh 7 j révocable), RBAC
`admin`/`member`/`viewer`, collections + appartenances (permissions v1 testées),
squelette FastAPI documenté (OpenAPI, health), shell React avec design system complet
(tokens OKLCH clair/sombre, WCAG AA), CI GitHub Actions. Tout est dérivé de
`docs/architecture.md` (Phase 0 validée) — aucun arbitrage ouvert.

## Technical Context

**Language/Version**: Python 3.13 (uv workspace) ; TypeScript 5 / Node 24 (npm)

**Primary Dependencies**: FastAPI, SQLAlchemy 2 async, alembic, pydantic-settings,
argon2-cffi, PyJWT, structlog (rate-limit maison, cf. research R5) ; React 18, Vite 6, Tailwind 4, Radix primitives,
TanStack Query 5, Zustand 5, react-router 7

**Storage**: PostgreSQL 17 + pgvector (runtime, compose) ; SQLite (aiosqlite) pour les
tests unitaires ; Redis (posé au compose, pas encore consommé par le socle)

**Testing**: pytest + pytest-asyncio + httpx (ASGI) ; vitest + Testing Library

**Target Platform**: Docker Compose (référence) ; dev natif Windows sans Docker

**Project Type**: Web application (monorepo apps/ + packages/)

**Performance Goals**: démarrage API < 5 s ; suite de vérification complète < 5 min (SC-006)

**Constraints**: config fail-fast nommant les variables (SC-004) ; WCAG AA (SC-005) ;
aucun secret en clair (constitution I) ; filtrage collections testé (constitution VI)

**Scale/Scope**: 1–5 utilisateurs, 3 écrans (login, shell, collections), ~10 endpoints

## Constitution Check

*GATE: passée avant Phase 0, re-vérifiée après Phase 1.*

| Principe | Impact sur 001 | Statut |
|---|---|---|
| I. Local-first sans clé API | Aucun appel LLM/externe dans le socle ; clé Fernet générée localement | ✅ |
| II. Réponses citées | N/A (pas de chat en 001) — tables d'audit posées | ✅ |
| III. Contenu = donnée | N/A (pas d'ingestion en 001) | ✅ |
| IV. Postgres source de vérité + interfaces | SQLAlchemy async unique ; pas d'accès direct hors repositories ; interfaces stores arrivent en 002 (rien à violer ici) | ✅ |
| V. IR + connecteurs plugin | N/A (002) — emplacements monorepo posés | ✅ |
| VI. Permissions collections | Modèle + filtrage + tests dédiés dans CE socle | ✅ |
| VII. Qualité vérifiée | TDD logique métier, ruff+mypy strict, eslint+tsc, CI bloquante | ✅ |

Aucune violation → Complexity Tracking vide.

## Project Structure

### Documentation (this feature)

```text
specs/001-socle/
├── spec.md
├── plan.md              # ce fichier
├── research.md          # décisions héritées Phase 0 + choix résiduels
├── data-model.md        # users, refresh_sessions, collections, memberships, audit
├── quickstart.md        # démarrage + vérification native
├── contracts/api.md     # contrat REST v1 (auth, users, collections, health)
└── tasks.md             # /speckit-tasks
```

### Source Code (repository root)

```text
apps/
├── api/
│   ├── pyproject.toml
│   ├── src/helixrag_api/
│   │   ├── main.py              # app factory, lifespan, CORS, rate-limit, erreurs
│   │   ├── deps.py              # DI : session DB, user courant, gardes de rôle
│   │   └── routers/             # health.py, auth.py, users.py, collections.py
│   ├── alembic/                 # env async + versions/
│   └── tests/                   # unit/ (SQLite) : auth, rbac, collections, config
├── workers/                     # placeholder ARQ (pyproject + main vide documenté)
│   └── src/helixrag_workers/
└── web/
    ├── package.json  vite.config.ts  tsconfig.json
    ├── src/
    │   ├── design/tokens.css    # tokens OKLCH, typo, espacements, ombres, durées
    │   ├── components/ui/       # Button, Input, Field, Toast, Skeleton, ThemeToggle…
    │   ├── lib/api.ts           # client fetch typé + refresh automatique
    │   ├── stores/auth.ts       # Zustand (session)
    │   ├── pages/               # LoginPage, CollectionsPage, placeholders sections
    │   ├── app/                 # AppShell (sidebar, menu user), router, providers
    │   └── main.tsx
    └── tests/                   # vitest : rendu login, garde de route, thème

packages/
├── core/
│   ├── pyproject.toml
│   └── src/helixrag_core/
│       ├── config.py            # Settings pydantic-settings fail-fast
│       ├── db.py                # engine/session async, Base
│       ├── models/              # user.py, collection.py, audit.py
│       ├── security.py          # argon2, JWT encode/decode
│       ├── services/            # auth_service.py, user_service.py, collection_service.py
│       └── logging.py           # structlog JSON
└── shared-types/                # généré OpenAPI → TS (posé, script en 003)

infra/
├── compose/docker-compose.dev.yml
├── compose/.env.example
└── docker/{api.Dockerfile, web.Dockerfile}

.github/workflows/ci.yml
```

**Structure Decision**: monorepo web-app conforme à `docs/architecture.md` §3. La
logique métier vit dans `packages/core` (services purs testables sans HTTP) ; `apps/api`
n'est qu'une couche routes/DI ; `apps/web` consomme le contrat REST v1.

## Complexity Tracking

Aucune violation constitutionnelle — section vide.
