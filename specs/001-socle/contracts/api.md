# Contrat REST v1 — 001-socle

Base : `/api/v1`. Auth : `Authorization: Bearer <access>` sauf mention. Erreurs :
enveloppe unique `{"error": {"code": str, "message": str, "details"?: any}}` (R8).
OpenAPI servie sur `/api/docs` (+ `/api/openapi.json`).

## Santé

| Méthode | Route | Auth | Réponse |
|---|---|---|---|
| GET | `/health` | non | `{status: "ok"\|"degraded", checks: {database: bool, redis: bool\|null}, version}` — 200 même dégradé |

## Auth

| Méthode | Route | Corps | Réponse | Notes |
|---|---|---|---|---|
| POST | `/auth/login` | `{email, password}` | `{access_token, user: UserOut}` + cookie httpOnly `refresh_token` | 401 `invalid_credentials` (générique) ; rate-limit 5/min → 429 `rate_limited` |
| POST | `/auth/refresh` | — (cookie) | `{access_token, user: UserOut}` + rotation cookie | 401 si expiré/révoqué ; réutilisation → révocation famille |
| POST | `/auth/logout` | — (cookie) | 204, cookie purgé | révoque la session courante |
| GET | `/auth/me` | Bearer | `UserOut` | |

`UserOut = {id, email, display_name, role, is_active, created_at}` — jamais de hash.
Access token : JWT HS256 `{sub, role, exp(15 min), iat, jti}`.
Cookie refresh : `httpOnly; SameSite=Lax; Secure` (Secure désactivable en dev http),
path restreint à `/api/v1/auth`.

## Users (admin uniquement — 403 `forbidden` sinon)

| Méthode | Route | Corps | Réponse |
|---|---|---|---|
| GET | `/users` | — | `UserOut[]` |
| POST | `/users` | `{email, password, display_name?, role?}` | 201 `UserOut` ; 409 `email_taken` |
| PATCH | `/users/{id}` | `{display_name?, role?, is_active?, password?}` | `UserOut` ; 409 `last_admin` si rétrogradation/désactivation du dernier admin |

## Collections

Visibilité filtrée par appartenance (admin voit tout). Écritures : admin uniquement en 001.

| Méthode | Route | Corps | Réponse |
|---|---|---|---|
| GET | `/collections` | — | `CollectionOut[]` (filtré) |
| POST | `/collections` | `{name, description?}` | 201 ; 409 `name_taken` |
| PATCH | `/collections/{id}` | `{name?, description?}` | `CollectionOut` |
| DELETE | `/collections/{id}` | — | 204 |
| GET | `/collections/{id}/members` | — | `{user: UserOut, collection_role}[]` |
| PUT | `/collections/{id}/members/{user_id}` | `{collection_role?}` | 204 (upsert) |
| DELETE | `/collections/{id}/members/{user_id}` | — | 204 |

`CollectionOut = {id, name, description, member_count, created_at}`.
Accès à une collection non visible : 404 `not_found` (pas 403 — ne révèle pas l'existence).
