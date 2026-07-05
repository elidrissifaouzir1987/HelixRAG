# Research — 001-socle

La quasi-totalité des décisions vient de la Phase 0 validée (`docs/architecture.md`,
arbitrages D1–D5). Ce document consigne les choix résiduels propres au socle.

## R1 — Bibliothèque JWT

- **Decision**: PyJWT.
- **Rationale**: python-jose est peu maintenu (CVE passées) ; PyJWT est la référence
  active, API minimale suffisante (HS256, exp/iat/sub/jti).
- **Alternatives considered**: python-jose (rejeté, maintenance), authlib (surdimensionné
  pour du JWT simple ; redevient candidat quand l'implémentation OIDC arrivera).

## R2 — Hachage mots de passe

- **Decision**: argon2-cffi (Argon2id, paramètres par défaut de la lib).
- **Rationale**: recommandation OWASP actuelle ; passlib est en fin de vie et incompatible
  avec les versions récentes de ses backends.
- **Alternatives considered**: bcrypt (acceptable mais inférieur), passlib (rejeté).

## R3 — Refresh tokens révocables

- **Decision**: table `refresh_sessions` (jti, user, hash du token, expires_at,
  revoked_at) ; rotation à chaque refresh, détection de réutilisation → révocation de la
  famille.
- **Rationale**: FR-002/edge cases exigent la révocation serveur ; le JWT stateless seul
  ne sait pas révoquer. Access token 15 min stateless (pas de lookup DB par requête).
- **Alternatives considered**: sessions Redis (Redis pas encore consommé en 001, et la
  constitution IV privilégie Postgres comme source de vérité) ; blocklist JWT (complexité
  équivalente sans l'audit).

## R4 — Tests unitaires sans Docker

- **Decision**: SQLite en mémoire via aiosqlite pour les tests des services et routes ;
  les modèles du socle n'utilisent aucun type Postgres-spécifique (UUID stockés en
  `Uuid` SQLAlchemy portable, JSON portable). Les migrations alembic ciblent Postgres et
  sont vérifiées par compilation offline (`alembic upgrade head --sql`).
- **Rationale**: pas de Docker sur la machine (contrainte utilisateur) ; les types
  pgvector n'arrivent qu'en 002 — le socle reste portable. En 002, les tests
  d'intégration Postgres tourneront dans la CI (service container).
- **Alternatives considered**: testcontainers (impossible localement), Postgres embarqué
  (fragile sous Windows).

## R5 — Rate limiting

- **Decision**: limiteur fenêtre glissante maison (`helixrag_core.ratelimit`, in-memory)
  sur `/auth/login` (clés IP **et** email normalisé) et `/auth/refresh` (IP), 5/min.
- **Rationale**: FR-013 exige une clé par compte ET par origine ; slowapi ne sait clé
  que sur la requête (pas le corps) sans contorsions. 20 lignes testables, zéro
  dépendance ; l'interface se rebranche sur Redis quand on scalera.
- **Alternatives considered**: slowapi (rejeté : clé par email inaccessible proprement).

## R6 — Tailwind 4 + Radix sans shadcn CLI

- **Decision**: Tailwind 4 (config CSS-first via `@theme`), primitives Radix importées
  directement, composants UI écrits maison dans `components/ui/` en consommant les
  tokens ; pas de generator shadcn.
- **Rationale**: le design system est custom (constitution VII « pas de rendu
  template ») ; shadcn CLI injecte du style par défaut qu'on réécrirait de toute façon ;
  Tailwind 4 aligne les tokens sur des variables CSS natives (OKLCH), réutilisables hors
  Tailwind (viewer PDF, graphe plus tard).
- **Alternatives considered**: shadcn CLI (rejeté : divergence immédiate), CSS modules
  purs (perte de vélocité utilitaire).

## R7 — Bootstrap admin

- **Decision**: au lifespan de l'API : si aucun user `admin` actif n'existe, création
  depuis `HELIXRAG_ADMIN_EMAIL` / `HELIXRAG_ADMIN_PASSWORD` (obligatoires) ; si un admin
  existe, aucune écriture (idempotent, ne réécrase jamais un mot de passe modifié).
- **Rationale**: FR-001 + edge case bootstrap idempotent ; pas de CLI séparée à ce stade.

## R8 — Gestion des erreurs API

- **Decision**: enveloppe d'erreur unique `{"error": {"code", "message", "details?"}}`,
  codes stables (`invalid_credentials`, `forbidden`, `not_found`, `validation_error`,
  `rate_limited`, `last_admin`), handlers globaux (validation pydantic incluse).
- **Rationale**: le frontend mappe des messages FR propres sur `code` ; contrat testable.
