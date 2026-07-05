# Tasks: Socle de la plateforme (Omniscia)

**Input**: specs/001-socle/ (spec.md, plan.md, research.md, data-model.md, contracts/api.md, quickstart.md)
**Tests**: TDD demandé sur les services métier et le filtrage permissions (constitution VII).

## Phase 1 : Setup (monorepo)

- [x] T001 Créer l'arborescence monorepo (apps/api, apps/workers, apps/web, packages/core, packages/shared-types, infra/, .github/) + `.gitignore` racine + `README.md` (pitch, prérequis, quickstart) à la racine du dépôt
- [x] T002 Configurer le uv workspace : `pyproject.toml` racine (workspace members, ruff, mypy strict, pytest), `packages/core/pyproject.toml`, `apps/api/pyproject.toml`, `apps/workers/pyproject.toml` (placeholder documenté) ; `uv sync` passe
- [x] T003 [P] Scaffolder apps/web : `package.json` (React 18, Vite 6, TS 5, Tailwind 4, Radix, TanStack Query, Zustand, react-router, vitest, Testing Library, eslint, prettier), `vite.config.ts` (proxy /api→8000), `tsconfig.json`, `index.html`, `src/main.tsx` minimal ; `npm install` + `npm run build` passent
- [x] T004 [P] Écrire infra/compose/docker-compose.dev.yml (postgres 17 pgvector, redis 7, api, web), infra/docker/api.Dockerfile + web.Dockerfile (multi-stage), infra/compose/.env.example exhaustif commenté (toutes variables HELIXRAG_*)

## Phase 2 : Foundational (bloquant pour toutes les stories)

- [x] T005 packages/core/src/helixrag_core/config.py : `Settings` pydantic-settings (database_url, jwt_secret ≥ 32 car., admin_email/password, durées tokens, cors_origins, env, redis_url optionnel en 001) — fail-fast avec message listant chaque variable manquante/invalide ; + `logging.py` structlog JSON
- [x] T006 [P] Test unitaire config fail-fast dans apps/api/tests/unit/test_config.py : variable manquante → erreur nommant la variable ; secret trop court → refus (SC-004)
- [x] T007 packages/core/src/helixrag_core/db.py (engine async, session factory, Base, naming convention) + models/ : user.py, collection.py (Collection + CollectionMember), audit.py conformes à data-model.md (types portables SQLite/Postgres)
- [x] T008 packages/core/src/helixrag_core/security.py : argon2id hash/verify, JWT HS256 encode/decode (sub, role, exp, iat, jti), génération refresh token opaque + SHA-256
- [x] T009 Initialiser alembic dans apps/api/alembic/ (env async) + migration 0001 (users, refresh_sessions, collections, collection_members, audit_log) ; vérif offline `alembic upgrade head --sql`
- [x] T010 apps/api/src/helixrag_api/main.py : app factory FastAPI (root_path /api, OpenAPI /api/docs), lifespan (init DB + bootstrap admin idempotent R7), CORS, handlers d'erreurs → enveloppe R8, rate-limit maison (R5) ; + deps.py (session, current_user, require_role)

## Phase 3 : US1 — Se connecter et accéder à l'application (P1) 🎯 MVP

**Goal** : login/logout/session persistante + shell navigable. **Independent test** : scénarios d'acceptation US1 automatisés + quickstart §2-3.

- [x] T011 [P] [US1] Tests TDD auth_service dans apps/api/tests/unit/test_auth_service.py : login ok, mauvais mot de passe (générique), user inactif, refresh rotation, réutilisation → révocation famille, logout, bootstrap idempotent
- [x] T012 [US1] Implémenter packages/core/src/helixrag_core/services/auth_service.py (login, refresh avec rotation+détection réutilisation, logout, bootstrap_admin) — tests T011 verts
- [x] T013 [US1] Routes apps/api/src/helixrag_api/routers/auth.py (POST login/refresh/logout, GET me) conformes à contracts/api.md (cookie httpOnly refresh, rate-limit 5/min login+refresh, audit login/login_failed) + apps/api/tests/unit/test_auth_routes.py (httpx ASGI, SQLite)
- [x] T014 [US1] Route apps/api/src/helixrag_api/routers/health.py (GET /health : database ping, redis optionnel null) + test
- [x] T015 [P] [US1] Design system apps/web/src/design/tokens.css : palette OKLCH clair/sombre (data-theme), typo Inter + JetBrains Mono, échelle 4px, rayons, ombres, durées 150-250ms, focus rings WCAG AA ; import polices locales (@fontsource)
- [x] T016 [P] [US1] Composants apps/web/src/components/ui/ : Button, Input, Field (label+erreur+aria), Spinner, Skeleton, Toast (Radix), ThemeToggle (persisté localStorage, prefers-color-scheme par défaut)
- [x] T017 [US1] Client API apps/web/src/lib/api.ts (fetch typé, access token mémoire, refresh auto sur 401 avec file d'attente, mapping codes erreur → messages FR) + store apps/web/src/stores/auth.ts (Zustand : user, status)
- [x] T018 [US1] Pages : apps/web/src/pages/LoginPage.tsx (formulaire accessible, erreurs élégantes, double-submit guard) + apps/web/src/app/AppShell.tsx (sidebar navigation — Chat/Bibliothèque/Graphe/Connecteurs grisés « à venir », Collections actif —, menu utilisateur avec rôle + déconnexion) + router avec garde d'auth (redirect login, retour URL demandée)
- [x] T019 [US1] Tests apps/web/tests/ : LoginPage (soumission, erreur invalid_credentials), garde de route (non connecté → login), ThemeToggle (persistance) — vitest + Testing Library

**Checkpoint** : US1 démontrable de bout en bout (quickstart §1-3).

## Phase 4 : US2 — Administrer utilisateurs et collections (P2)

**Goal** : CRUD users (admin), collections + membres, filtrage par appartenance testé. **Independent test** : scénarios US2 + quickstart §5.

- [x] T020 [P] [US2] Tests TDD user_service + collection_service dans apps/api/tests/unit/test_user_service.py et test_collection_service.py : création (email normalisé, doublon), rôles, dernier admin (409 last_admin), désactivation → révocation sessions ; **filtrage** : member hors collection → liste vide + accès direct not_found, admin voit tout, viewer refusé en écriture (SC-003)
- [x] T021 [US2] Implémenter services/user_service.py et services/collection_service.py (requêtes filtrées par appartenance, jamais de post-filtrage) — tests T020 verts
- [x] T022 [US2] Routes routers/users.py + routers/collections.py conformes à contracts/api.md (require_role, audit des actions admin, 404 pour collection non visible) + tests routes RBAC dans apps/api/tests/unit/test_rbac_routes.py
- [x] T023 [US2] Page apps/web/src/pages/CollectionsPage.tsx : liste (TanStack Query, skeletons, empty state illustré), création/rename/suppression (admin), gestion membres (dialog Radix accessible) ; admin users minimal dans apps/web/src/pages/UsersPage.tsx (liste, création, rôle, désactivation)
- [x] T024 [US2] Tests frontend : CollectionsPage (empty state, création), visibilité conditionnelle des actions admin selon rôle

**Checkpoint** : US1 + US2 indépendamment démontrables.

## Phase 5 : US3 — Environnement reproductible et vérifiable (P3)

**Goal** : one-command dev + CI bloquante. **Independent test** : quickstart complet sur clone propre + CI verte.

- [x] T025 [P] [US3] Scripts racine : `Makefile` + `scripts/dev.ps1` (démarrage natif api+web), `scripts/verify.ps1` (ruff, mypy, pytest, eslint, tsc, vitest, build — SC-006) ; README mis à jour (quickstart §Démarrage)
- [x] T026 [P] [US3] CI .github/workflows/ci.yml : jobs backend (uv sync, ruff, mypy, pytest) et frontend (npm ci, eslint, tsc, vitest, build) sur push/PR, cache uv+npm
- [x] T027 [US3] Exécuter la vérification quickstart de bout en bout sur la machine (env complet, health vert, config incomplète → échec nommé) et corriger tout écart

## Phase 6 : Polish

- [x] T028 [P] Audit accessibilité login + shell (contrastes tokens, parcours clavier, aria) — corrections incluses (SC-005)
- [x] T029 [P] Relecture croisée spec ↔ implémentation (`/speckit-analyze`), rapport fait/reste-à-faire, mise à jour docs/architecture.md si écarts
- [x] T030 Commits propres par phase + merge FF `001-socle` → `main` local après verte finale

## Dependencies & Parallel

- Phase 1 → Phase 2 → (US1 → US2) ; US3 partiellement parallèle (T025/T026 dès Phase 2 finie) ; Polish en dernier.
- US2 dépend de US1 uniquement pour le client API/le shell (T017/T018) — les services backend T020-T022 ne dépendent que de la Phase 2.
- Parallélisables notables : T003/T004 ; T006 ; T011/T015/T016 ; T020 pendant le frontend US1 ; T025/T026.

## Implementation Strategy

MVP = Phases 1-3 (US1). Livraison incrémentale : checkpoint démontrable après chaque
story ; la porte de sortie de la feature est `scripts/verify.ps1` vert + quickstart validé.
