# Feature Specification: Socle de la plateforme (Omniscia)

**Feature Branch**: `001-socle`

**Created**: 2026-07-05

**Status**: Draft

**Input**: User description: "Socle HelixRAG/Omniscia — Phase 1 du prompt produit : monorepo, environnement de dev reproductible, authentification + rôles + collections (modèle de permissions v1), squelette API documenté, shell frontend avec design system, CI."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Se connecter et accéder à l'application (Priority: P1)

Au premier démarrage, un compte administrateur initial existe (défini par la
configuration). L'administrateur ouvre l'application web, voit une page de connexion
soignée (clair/sombre), se connecte avec email + mot de passe, arrive sur le shell de
l'application (barre latérale de navigation, zone principale, menu utilisateur) et sa
session persiste entre rechargements jusqu'à déconnexion ou expiration.

**Why this priority**: sans authentification ni shell, aucune feature ultérieure n'a de
support ; c'est la tranche minimale démontrable.

**Independent Test**: démarrer l'environnement, se connecter avec le compte bootstrap,
vérifier l'arrivée sur le shell, recharger la page (session conservée), se déconnecter
(retour login), tenter un identifiant invalide (erreur claire, pas de fuite d'info).

**Acceptance Scenarios**:

1. **Given** la plateforme démarrée avec un admin bootstrap configuré, **When** il saisit
   ses identifiants valides, **Then** il accède au shell et son rôle `admin` est visible
   dans le menu utilisateur.
2. **Given** un utilisateur connecté, **When** il recharge l'application, **Then** sa
   session est restaurée sans nouvelle saisie (jusqu'à expiration du refresh).
3. **Given** des identifiants invalides, **When** il tente de se connecter, **Then** un
   message générique « identifiants invalides » s'affiche (pas d'indication email vs mot
   de passe) et les tentatives sont limitées en fréquence.
4. **Given** un utilisateur non connecté, **When** il demande une page protégée,
   **Then** il est redirigé vers la connexion.

---

### User Story 2 - Administrer utilisateurs et collections (Priority: P2)

L'administrateur crée des utilisateurs (email, mot de passe initial, rôle
`admin`/`member`/`viewer`), crée des collections (les futurs périmètres de connaissance)
et affecte des utilisateurs aux collections. Un `member` hors d'une collection ne doit
jamais voir son contenu — ce filtrage est posé dès le socle et testé.

**Why this priority**: le modèle de permissions v1 (collections + RBAC) est un principe
constitutionnel (VI) ; le poser dès le socle évite de le rétrofitter.

**Independent Test**: en tant qu'admin, créer un user `member`, une collection A, ne pas
l'y affecter ; vérifier via l'API que le member liste zéro collection ; l'affecter ;
vérifier qu'il voit A ; vérifier qu'un `viewer` ne peut pas créer de collection.

**Acceptance Scenarios**:

1. **Given** un admin connecté, **When** il crée un utilisateur avec un rôle, **Then**
   l'utilisateur peut se connecter et ses capacités correspondent au rôle.
2. **Given** un member non affecté à la collection A, **When** il liste les collections,
   **Then** A n'apparaît pas et tout accès direct à A est refusé.
3. **Given** un viewer, **When** il tente une opération d'écriture (créer une
   collection, un utilisateur), **Then** l'opération est refusée avec une erreur explicite.
4. **Given** un non-admin, **When** il tente d'accéder à l'administration des
   utilisateurs, **Then** l'accès est refusé.

---

### User Story 3 - Environnement reproductible et vérifiable (Priority: P3)

Un développeur clone le dépôt, copie l'exemple de configuration, lance une commande
unique et obtient l'environnement complet (données + API + web). Si une variable
obligatoire manque ou est invalide, le démarrage échoue immédiatement avec un message
désignant précisément la variable. La CI vérifie lint, types et tests sur chaque push.

**Why this priority**: garantit la vélocité et la fiabilité des 5 features suivantes ;
constitutionnel (VII, config fail-fast).

**Independent Test**: supprimer une variable obligatoire → le démarrage échoue en la
nommant ; configuration complète → tous les services démarrent et l'état de santé est
vert ; exécuter la suite de vérification locale → tout est vert.

**Acceptance Scenarios**:

1. **Given** une configuration incomplète, **When** l'API démarre, **Then** elle s'arrête
   immédiatement en listant chaque variable manquante/invalide.
2. **Given** l'environnement démarré, **When** on interroge l'état de santé, **Then**
   l'état de l'API, de la base et du cache est rapporté.
3. **Given** un push sur le dépôt, **When** la CI s'exécute, **Then** lint, vérification
   de types et tests backend + frontend passent (ou le push est marqué en échec).

---

### Edge Cases

- Expiration du jeton d'accès en cours d'usage → renouvellement transparent via le jeton
  de rafraîchissement ; si celui-ci est expiré/révoqué → retour à la connexion sans perte
  de l'URL demandée.
- Suppression/désactivation d'un utilisateur connecté → ses jetons de rafraîchissement
  sont révoqués ; l'accès cesse au plus tard à l'expiration de l'access token.
- Dernier admin : impossible de supprimer ou rétrograder le dernier compte `admin`.
- Double soumission du formulaire de connexion, mot de passe très long (> 1 ko refusé),
  email non normalisé (casse/espaces) → normalisation à l'inscription et à la connexion.
- Bootstrap idempotent : redémarrer la plateforme ne recrée pas ni n'écrase l'admin
  existant (et ne réinitialise pas son mot de passe modifié).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Le système DOIT créer au premier démarrage un compte administrateur
  initial à partir de la configuration, de façon idempotente.
- **FR-002**: Les utilisateurs DOIVENT pouvoir se connecter par email + mot de passe et
  se déconnecter ; les sessions persistent entre rechargements et expirent (accès courte
  durée, rafraîchissement longue durée révocable).
- **FR-003**: Les mots de passe DOIVENT être stockés sous forme de hachage robuste ;
  aucune donnée d'identification n'apparaît en clair dans les journaux.
- **FR-004**: Le système DOIT appliquer trois rôles — `admin` (tout), `member` (usage +
  contenu de ses collections), `viewer` (lecture seule de ses collections) — vérifiés
  côté serveur sur chaque opération.
- **FR-005**: Les admins DOIVENT pouvoir créer/lister/modifier/désactiver des
  utilisateurs ; le dernier admin ne peut être ni supprimé ni rétrogradé.
- **FR-006**: Les admins DOIVENT pouvoir créer/renommer/supprimer des collections et
  gérer leurs membres ; toute lecture de collections est filtrée par appartenance
  (un admin voit tout).
- **FR-007**: L'API DOIT exposer une documentation interactive de son contrat et un
  point d'état de santé couvrant ses dépendances (base, cache).
- **FR-008**: La configuration DOIT être validée au démarrage (fail-fast) avec messages
  nommant chaque variable en cause ; un fichier d'exemple exhaustif et commenté est fourni.
- **FR-009**: L'application web DOIT offrir : page de connexion, shell navigable (barre
  latérale, zone principale, menu utilisateur), thèmes clair/sombre persistés, états de
  chargement (skeletons) et messages d'erreur élégants.
- **FR-010**: L'interface DOIT respecter WCAG AA (contrastes, navigation clavier
  complète, focus visibles) et reposer sur un design system de tokens (pas de rendu
  « template »).
- **FR-011**: L'environnement de développement complet DOIT démarrer via une commande
  unique documentée ; les tests backend et frontend s'exécutent nativement sans conteneur.
- **FR-012**: La CI DOIT exécuter lint, vérification de types et tests backend +
  frontend sur chaque push et bloquer en cas d'échec.
- **FR-013**: Les tentatives de connexion DOIVENT être limitées en fréquence par compte
  et par origine ; les échecs et actions d'administration sont journalisés (audit).

### Key Entities

- **Utilisateur** : email (unique, normalisé), hachage du mot de passe, rôle, actif/désactivé,
  horodatages ; possède des sessions de rafraîchissement révocables.
- **Collection** : nom, description ; futur périmètre de toute connaissance ingérée.
- **Appartenance** : lien utilisateur ↔ collection (avec rôle de collection réservé pour
  plus tard) ; porte le filtrage de visibilité.
- **Entrée d'audit** : qui, quoi, quand, sur quoi — pour connexions et actions d'administration.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un nouvel arrivant passe de `git clone` à une application fonctionnelle et
  connectée en moins de 10 minutes en suivant le README.
- **SC-002**: 100 % des scénarios d'acceptation des stories 1–3 passent, démontrés par
  des tests automatisés.
- **SC-003**: Un utilisateur non membre d'une collection n'y accède par aucun chemin
  (liste, accès direct) — vérifié par des tests dédiés qui échouent si le filtrage disparaît.
- **SC-004**: Une configuration invalide produit un échec de démarrage en moins de 5 s
  avec le nom exact de chaque variable fautive.
- **SC-005**: La page de connexion et le shell atteignent WCAG AA (contraste ≥ 4.5:1,
  parcours clavier complet vérifié).
- **SC-006**: La suite de vérification complète (lint + types + tests, deux stacks)
  s'exécute localement en moins de 5 minutes.

## Assumptions

- L'auto-inscription publique est **hors périmètre** : seuls les admins créent des
  comptes (labo 1–5 utilisateurs). Une interface d'admin utilisateurs minimale suffit ;
  le tableau de bord d'administration complet arrive en feature 006.
- Les écrans du socle se limitent à : connexion, shell (navigation vide pointant les
  futures sections), page « Collections » minimale (liste/création/membres) et menu
  utilisateur. Bibliothèque, chat, graphe, connecteurs arrivent en 002+.
- Le service d'inférence ML, les workers d'ingestion et tout le pipeline RAG sont hors
  périmètre du socle (002+) ; seuls leurs emplacements de monorepo sont posés.
- La machine de dev n'a pas Docker : les fichiers d'orchestration sont livrés et
  documentés, mais la vérification locale se fait nativement (base de test embarquée
  côté unitaire).
- Langue de l'UI : français d'abord, structure prête pour l'i18n (chaînes centralisées).
