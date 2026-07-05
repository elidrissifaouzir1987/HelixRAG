# Feature Specification: Administration, onboarding & packaging final

**Feature Branch**: `006-admin-packaging`

**Created**: 2026-07-06

**Status**: Livrée — T001-T014 faites, SC-001..007 validées (voir rapport-final.md)

**Input**: User description: "Phase 6 (finale) : le tableau de bord d'administration (analytics d'usage, quotas), l'accueil guidé du premier lancement, un jeu de démo prêt à l'emploi, la documentation complète, les manifestes de déploiement de base — et les passes qualité qui closent le produit."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Piloter l'usage depuis l'administration (Priority: P1)

L'administrateur ouvre un tableau de bord : volumes (documents, passages, entités,
conversations), activité récente (questions posées, coût cumulé par fournisseur et
par modèle), qualité (taux de réponses « aucune source », documents les plus cités,
questions récentes), santé (état des services, file d'ingestion, dernière synchro
par source). Il peut fixer un **quota mensuel de coût par utilisateur** ; un
utilisateur qui l'atteint est bloqué proprement sur les modèles payants (les modèles
locaux restent utilisables) avec un message clair.

**Why this priority**: c'est l'écran qui rend la plateforme administrable au
quotidien — et la promesse « analytics d'usage » du produit.

**Independent Test**: après quelques conversations, le tableau montre des chiffres
cohérents (coût total = somme des messages, top documents = citations réelles) ;
fixer un quota bas → l'utilisateur est bloqué sur Claude avec message, mais peut
continuer sur Ollama.

**Acceptance Scenarios**:

1. **Given** de l'activité passée, **When** j'ouvre l'administration, **Then** je
   vois volumes, coût par fournisseur/modèle, taux « aucune source », top documents
   cités et questions récentes — chiffres exacts vis-à-vis de la base.
2. **Given** un quota mensuel fixé à X €, **When** un utilisateur le dépasse,
   **Then** ses requêtes vers les modèles payants sont refusées avec un message
   expliquant quota et échéance, et les modèles locaux restent disponibles.
3. **Given** un non-admin, **Then** le tableau de bord lui est inaccessible.
4. **Given** l'état de santé, **Then** l'indisponibilité du service d'analyse ou du
   modèle local est visible d'un coup d'œil.

---

### User Story 2 - Être guidé au premier lancement (Priority: P2)

Au premier lancement (corpus vide), l'utilisateur est accueilli par un parcours
guidé : ① créer sa première collection et y déposer des documents (ou charger le
**jeu de démo** en un clic), ② suivre l'ingestion, ③ poser sa première question
suggérée. Le parcours disparaît une fois le corpus vivant et reste accessible depuis
l'aide.

**Why this priority**: la première impression du produit ; élimine la page blanche.

**Independent Test**: base vide → l'accueil guidé apparaît ; « Charger la démo » →
documents multi-formats ingérés avec progression ; la question suggérée donne une
réponse citée ; au rechargement, l'accueil normal a repris.

**Acceptance Scenarios**:

1. **Given** un corpus vide, **When** j'arrive sur l'application, **Then** le
   parcours guidé s'affiche avec les trois étapes et leurs états.
2. **Given** le clic « Charger le jeu de démo », **Then** un corpus multi-formats
   (texte, bureautique, image, audio, code) s'ingère avec progression visible, sans
   aucune clé API.
3. **Given** l'ingestion terminée, **Then** une première question suggérée mène à
   une réponse citée en un clic.
4. **Given** un corpus non vide, **Then** le parcours ne s'impose plus.

---

### User Story 3 - Installer, administrer et étendre grâce à la documentation (Priority: P3)

Un nouvel utilisateur suit le README (présentation, captures, installation native et
Docker) et arrive à une plateforme fonctionnelle ; un administrateur suit le guide
d'administration (utilisateurs, collections, fournisseurs, quotas, sauvegardes) ; un
développeur suit le guide « écrire un connecteur » et la doc d'architecture
(diagrammes) pour étendre la plateforme ; un déploiement Kubernetes de base est
fourni (manifestes commentés).

**Why this priority**: livrable exigé du produit ; conditionne l'adoption.

**Independent Test**: relecture croisée — chaque commande des guides est exécutable
telle quelle (vérifiée) ; les manifestes k8s passent une validation à sec ; la doc
connecteur permet d'en écrire un noir-sur-blanc (le squelette compile).

**Acceptance Scenarios**:

1. **Given** le README, **Then** installation native ET compose y sont exactes
   (commandes vérifiées), avec présentation honnête des capacités.
2. **Given** le guide connecteur, **Then** son squelette d'exemple est
   copiable-compilable et référence le protocole réel.
3. **Given** les manifestes k8s, **Then** ils sont syntaxiquement valides
   (validation à sec) et couvrent api/web/workers/ml + secrets d'exemple.

---

### User Story 4 - Clore la qualité (Priority: P4)

Passes finales : revue de code automatisée sur l'ensemble des changements récents
(défauts corrigés), audit UI (cohérence, accessibilité, états vides/erreurs — les
écarts corrigés), éval RAG au vert, suite complète chronométrée, et rapport de fin
de PROJET (les 6 phases, preuves, restes à faire).

**Why this priority**: la définition de « fini » du prompt initial.

**Acceptance Scenarios**:

1. **Given** la revue de code, **Then** les défauts réels identifiés sont corrigés
   ou consignés avec justification.
2. **Given** l'audit UI, **Then** chaque écran passe la grille (a11y, vides,
   erreurs, cohérence) avec les corrections appliquées.
3. **Given** le rapport de projet, **Then** il trace les 6 phases, les preuves live
   et les limites connues.

---

### Edge Cases

- Quota atteint EN COURS de mois puis relevé par l'admin → débloqué immédiatement.
- Quota et duel : un duel local+payant est refusé côté payant seulement (message).
- Statistiques sur base vide → zéros propres, jamais d'erreur.
- Jeu de démo rechargé deux fois → dédup naturelle (pas de doublons).
- Onboarding avec permissions member (pas de droit de créer une collection) →
  parcours adapté (« demandez à votre administrateur » ou collection existante).
- Coûts : les modèles locaux comptent 0 — le quota ne les bloque jamais.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Tableau de bord admin : volumes (documents/passages/entités/
  conversations/utilisateurs), coût cumulé par fournisseur et modèle (mois courant et
  total), taux de réponses « aucune source », top 10 documents cités, 20 dernières
  questions, santé des services (API, analyse ML, modèle local, file, sources en
  erreur) — chiffres issus des données réelles.
- **FR-002**: Quota mensuel de coût par utilisateur (défaut : illimité), modifiable
  par l'admin globalement et par utilisateur ; dépassement → refus des modèles à
  coût non nul avec message (quota, consommé, échéance) ; modèles locaux jamais
  bloqués ; l'admin voit la consommation par utilisateur.
- **FR-003**: Parcours de premier lancement (corpus vide) en 3 étapes avec états,
  incluant « Charger le jeu de démo » (un clic, admin) et une première question
  suggérée ; n'apparaît plus dès que le corpus est vivant ; jamais bloquant.
- **FR-004**: Jeu de démo versionné : générateur de documents synthétiques
  multi-formats (≥ 12 fichiers, ≥ 5 familles) + chargement via l'API — cohérent avec
  le corpus d'évaluation (l'éval RAG tourne dessus).
- **FR-005**: Documentation : README professionnel (présentation, captures ou
  placeholders explicites, install native + compose, dépannage), guide
  d'administration, guide « écrire un connecteur » (squelette compilable), doc
  d'architecture à jour (diagrammes) ; commandes toutes vérifiées.
- **FR-006**: Déploiement : images prod existantes documentées + manifestes
  Kubernetes de base (api/web/workers/ml-inference/postgres/redis, secrets
  d'exemple, commentaires) validés à sec.
- **FR-007**: Passes qualité : revue de code automatisée (défauts corrigés ou
  justifiés), audit UI transverse avec corrections, éval RAG non régressée,
  rapport de fin de projet.

### Key Entities

- **Quota** : plafond mensuel (global + surcharge par utilisateur), consommation
  courante (dérivée des messages), échéance (mois calendaire).
- **Statistiques** : agrégats calculés à la demande sur les tables existantes
  (aucune table nouvelle sauf réglage quota dans app_settings/users).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Les chiffres du tableau de bord correspondent exactement aux données
  (vérification croisée SQL sur ≥ 5 indicateurs) — testé + spot live.
- **SC-002**: Quota : utilisateur au-dessus du seuil → refus payant avec message,
  succès local — testé et démontré live (quota à 0,001 $ + Claude vs Ollama).
- **SC-003**: Sur base vierge, le parcours guidé mène de zéro à une réponse citée
  en ≤ 5 minutes chrono via le jeu de démo — démontré live.
- **SC-004**: le bouton d'onboarding / `POST /demo/seed` charge le jeu de démo sans
  clé API (`seed/generate_demo.py` génère le même corpus sur disque, outil dev) ;
  l'éval RAG passe ses seuils dessus.
- **SC-005**: Manifestes k8s valides à sec ; toutes les commandes des guides
  vérifiées exécutables.
- **SC-006**: Revue de code : zéro défaut « réel confirmé » restant sans correction
  ni justification ; audit UI : zéro écart bloquant restant.
- **SC-007**: Suite complète (backend+frontend+éval) verte, chronométrée, consignée
  au rapport de projet.

## Assumptions

- Quota = coût estimé (tarifs du catalogue) sur le mois calendaire — pas de
  facturation réelle ; réinitialisation implicite par le calcul mensuel.
- Captures d'écran du README : si l'environnement de capture n'est pas fiable
  (viewport), placeholders assumés listés pour une passe manuelle.
- Kubernetes « de base » = manifestes YAML commentés (pas de chart Helm complet) —
  suffisant pour le labo/POC, Helm noté comme extension.
- L'audit UI utilise la grille /impeccable ; la revue de code utilise l'outillage
  de revue automatisée disponible en local.
