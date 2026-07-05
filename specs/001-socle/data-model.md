# Data Model — 001-socle

Toutes les tables portent `id UUID` (PK, généré app), `created_at`, `updated_at`
(UTC, server-side). Types portables SQLite/Postgres (contrainte R4).

## users

| Colonne | Type | Contraintes |
|---|---|---|
| email | str(320) | unique, normalisé lower/trim, index |
| password_hash | str | argon2id, jamais sérialisé |
| display_name | str(120) | défaut = partie locale de l'email |
| role | enum `admin\|member\|viewer` | défaut `member` |
| is_active | bool | défaut true ; false = connexion refusée |

Règles : dernier admin actif non supprimable/rétrogradable (`last_admin`) ;
désactivation → révocation immédiate de toutes ses `refresh_sessions`.

## refresh_sessions

| Colonne | Type | Contraintes |
|---|---|---|
| user_id | UUID FK users | index, cascade delete |
| token_hash | str | SHA-256 du refresh token (jamais le token en clair) |
| family_id | UUID | famille de rotation |
| expires_at | datetime | access 15 min / refresh 7 j (config) |
| revoked_at | datetime? | null = valide |

Règles : rotation à chaque `/auth/refresh` (ancienne ligne révoquée, nouvelle émise,
même `family_id`) ; réutilisation d'un token révoqué → révocation de toute la famille.

## collections

| Colonne | Type | Contraintes |
|---|---|---|
| name | str(120) | unique, non vide |
| description | str(500) | optionnel |

## collection_members

| Colonne | Type | Contraintes |
|---|---|---|
| collection_id | UUID FK | PK composite, cascade |
| user_id | UUID FK | PK composite, cascade |
| collection_role | enum `editor\|reader` | défaut `reader` — réservé (non appliqué en v1) |

Règle de visibilité (constitution VI) : `admin` voit toutes les collections ;
`member`/`viewer` voient uniquement celles où ils sont membres — appliquée dans
`collection_service` (requête filtrée, jamais en post-filtrage) et testée.

## audit_log

| Colonne | Type | Contraintes |
|---|---|---|
| actor_id | UUID FK users? | null pour tentatives anonymes |
| action | str(60) | `auth.login`, `auth.login_failed`, `auth.refresh_reuse`, `user.create`, `user.update`, `user.deactivate`, `collection.create`, `collection.update`, `collection.delete`, `collection.member_add`, `collection.member_remove` |
| target_type | str(30)? | `user`, `collection`, … |
| target_id | UUID? | |
| detail | JSON | jamais de secret ni de mot de passe ; email en clair OK |

Append-only (aucune route de modification/suppression).

## Diagramme

```mermaid
erDiagram
    users ||--o{ refresh_sessions : "sessions"
    users }o--o{ collections : "collection_members"
    users ||--o{ audit_log : "acteur"
```
