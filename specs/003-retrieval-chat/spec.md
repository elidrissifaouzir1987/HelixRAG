# Feature Specification: Recherche & chat multi-modèle

**Feature Branch**: `003-retrieval-chat`

**Created**: 2026-07-05

**Status**: Draft

**Input**: User description: "Phase 3 : interroger le corpus ingéré en langage naturel — recherche hybride pertinente, réponses TOUJOURS citées avec accès direct au passage source, chat multi-modèle (fournisseurs cloud au choix + modèle local), conversations persistées et scopées, mode duel."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Poser une question et obtenir une réponse citée (Priority: P1)

Un membre ouvre le Chat, pose une question en langage naturel sur ses documents. La
plateforme cherche dans son corpus (sémantique + termes exacts + relations), assemble
les passages les plus pertinents et rédige une réponse **avec citations** : chaque
affirmation référence ses sources `[n]`, listées dans un panneau latéral (titre,
collection, page/section/timecode, extrait). La réponse s'affiche en continu (mot à
mot). Le tout fonctionne **sans aucune clé API** avec le modèle local.

**Why this priority**: c'est la promesse produit centrale — tout le pipeline 002
n'existe que pour ce moment. Constitution II : pas de réponse sans citation.

**Independent Test**: corpus de démo ingéré → question factuelle dont la réponse est
dans un document → réponse correcte, ≥ 1 citation pointant le bon document/page ;
question hors corpus → la plateforme dit explicitement qu'aucune source ne couvre le
sujet (pas d'invention présentée comme sourcée).

**Acceptance Scenarios**:

1. **Given** un corpus contenant la réponse, **When** je pose la question, **Then** la
   réponse streamée cite au moins un passage correct, et le panneau sources montre
   titre + ancrage (page/section/timecode) + extrait de chaque citation.
2. **Given** une question dont la réponse n'est PAS dans le corpus, **When** je la
   pose, **Then** la réponse indique clairement l'absence de source interne — aucune
   affirmation « sourcée » inventée.
3. **Given** une question contenant une référence exacte (code produit « OMN-1005 »),
   **When** je la pose, **Then** le passage la contenant est retrouvé (recherche
   lexicale) même si la formulation sémantique diffère.
4. **Given** aucun fournisseur cloud configuré, **When** je pose une question avec le
   modèle local, **Then** la réponse citée arrive sans aucune connexion sortante.
5. **Given** un member limité à la collection A, **When** il pose une question,
   **Then** seuls des passages de A sont cherchés et cités (jamais ceux de B).

---

### User Story 2 - Choisir son modèle, y compris les fournisseurs cloud (Priority: P2)

L'administrateur enregistre des clés de fournisseurs (Anthropic, OpenAI, Google,
endpoint compatible générique) — écrites une fois, jamais relisibles. L'utilisateur
choisit son modèle **par conversation** dans un sélecteur qui affiche coût, vitesse et
qualité indicatives, et peut changer de modèle en cours de conversation ; chaque
réponse garde la trace du modèle qui l'a produite et de son coût.

**Why this priority**: le « multi-modèle » est un différenciateur clé ; dépend d'US1.

**Independent Test**: enregistrer une clé (test), voir les modèles du fournisseur dans
le sélecteur, converser, changer de modèle en cours, vérifier modèle+coût par réponse ;
retirer la clé → modèles du fournisseur indisponibles avec message clair.

**Acceptance Scenarios**:

1. **Given** une clé enregistrée par l'admin, **When** un utilisateur ouvre le
   sélecteur, **Then** les modèles du fournisseur apparaissent avec coût/vitesse/qualité.
2. **Given** une conversation entamée avec le modèle A, **When** je passe au modèle B,
   **Then** la réponse suivante vient de B et chaque message affiche son modèle.
3. **Given** une clé invalide ou expirée, **When** une réponse est demandée, **Then**
   une erreur lisible s'affiche (sans exposer la clé) et la conversation reste intacte.
4. **Given** un utilisateur non-admin, **When** il consulte les réglages, **Then** il
   ne peut ni voir ni modifier les clés.

---

### User Story 3 - Conversations persistées, scopées et rejouables (Priority: P3)

Les conversations sont conservées : listées dans la barre latérale du Chat, renommables
(titre auto-généré au premier échange), supprimables. Une conversation peut être
**scopée** à une ou plusieurs collections (la recherche ne sort jamais du scope). On
peut régénérer la dernière réponse et cliquer une suggestion de question de suivi.

**Why this priority**: transforme l'outil de démo en outil de travail quotidien.

**Independent Test**: converser, recharger l'application → l'historique est là ;
scoper à la collection A → question dont la réponse n'est qu'en B → « aucune source » ;
régénérer → nouvelle réponse tracée ; suggestions cliquables après chaque réponse.

**Acceptance Scenarios**:

1. **Given** des conversations passées, **When** je recharge l'application, **Then**
   je les retrouve avec titres, dates et je peux reprendre n'importe laquelle.
2. **Given** une conversation scopée à la collection A, **When** la réponse n'existe
   que dans B, **Then** la plateforme répond « aucune source dans le périmètre ».
3. **Given** une réponse affichée, **When** je clique « Régénérer », **Then** une
   nouvelle réponse remplace l'ancienne (l'ancienne reste consultable dans le détail).
4. **Given** une réponse terminée, **Then** 2-3 questions de suivi pertinentes sont
   proposées et cliquables.

---

### User Story 4 - Ouvrir la source au bon endroit + mode duel (Priority: P4)

Cliquer une citation ouvre le document **au passage exact** : un PDF s'ouvre à la bonne
page avec le passage surligné, un audio/vidéo montre le transcript positionné au bon
timecode, un fichier code s'affiche à la bonne section. En mode duel, la même question
est envoyée à deux modèles côte à côte pour comparer les réponses (chacune avec ses
citations).

**Why this priority**: la citation cliquable ferme la boucle de confiance ; le duel
aide à choisir son modèle. Améliore US1/US2 sans les conditionner.

**Independent Test**: citer un PDF → viewer à la bonne page, passage surligné ; citer
un audio → transcript scrollé au timecode ; lancer un duel → deux réponses streamées en
parallèle, citations propres à chacune, possibilité de continuer avec l'un des deux.

**Acceptance Scenarios**:

1. **Given** une citation d'un PDF page 7, **When** je la clique, **Then** le viewer
   ouvre la page 7 et met le passage en évidence.
2. **Given** une citation d'un enregistrement, **When** je la clique, **Then** le
   transcript s'affiche positionné au timecode cité.
3. **Given** le mode duel avec modèles A et B, **When** je pose une question, **Then**
   deux réponses streament côte à côte, chacune avec ses citations, et je peux
   poursuivre la conversation avec celle de mon choix.

---

### Edge Cases

- Réponse interrompue en cours de flux (fournisseur en panne, réseau) → le partiel est
  conservé et marqué « interrompue », relance possible ; la conversation n'est jamais
  corrompue.
- Aucun passage au-dessus du seuil de pertinence → réponse « aucune source » explicite
  (jamais de contexte de remplissage de mauvaise qualité).
- Question très longue (> limite) → refus propre avec message.
- Collection du scope supprimée → la conversation reste lisible, le scope est signalé
  obsolète, la recherche continue sur les collections restantes autorisées.
- Deux questions envoyées en parallèle dans la même conversation → la seconde est
  refusée proprement tant que la première streame.
- Modèle local absent (service arrêté, modèle non tiré) → message actionnable
  (« démarrer Ollama / télécharger le modèle »), pas d'erreur brute.
- L'historique long dépasse la fenêtre du modèle → troncature contrôlée des plus
  anciens échanges, signalée dans le détail.
- Passage cité provenant d'une version obsolète (document re-ingéré depuis) → la
  citation indique la version, le viewer ouvre la version citée si conservée.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Toute réponse DOIT être produite à partir des passages du corpus
  autorisé de l'utilisateur (et du scope de la conversation) ; chaque affirmation
  s'appuyant sur une source DOIT porter une référence `[n]` résoluble en passage.
- **FR-002**: Quand aucune source pertinente n'existe, la réponse DOIT le dire
  explicitement ; les connaissances générales du modèle DOIVENT être distinguées des
  affirmations sourcées.
- **FR-003**: La recherche DOIT combiner similarité sémantique, correspondance exacte
  de termes (références, codes, noms propres) et relations du graphe (entités
  partagées), puis reclasser les meilleurs passages avant assemblage.
- **FR-004**: Les réponses DOIVENT s'afficher en continu (streaming), avec citations
  et compte d'usage émis au fil de l'eau ; l'interruption d'un flux laisse un état
  propre et relançable.
- **FR-005**: La plateforme DOIT fonctionner de bout en bout (recherche + réponse
  citée) sans aucune clé API, via le modèle local (constitution I).
- **FR-006**: Fournisseurs supportés : Anthropic, OpenAI, Google Gemini (clé `gemini`), local (Ollama),
  endpoint OpenAI-compatible générique — extensibles sans modifier le cœur ; clés
  gérées par l'admin, chiffrées au repos, write-only (jamais relues en clair), testables
  (« vérifier la connexion »).
- **FR-007**: Le choix du modèle est PAR conversation, modifiable en cours ; chaque
  message persiste modèle, tokens et coût estimé ; le sélecteur affiche coût/vitesse/
  qualité indicatifs par modèle.
- **FR-008**: Les conversations DOIVENT être persistées (titre auto au premier
  échange, renommage, suppression), listées par récence, et scopables à des
  collections ; le scope contraint STRICTEMENT la recherche.
- **FR-009**: Régénération de la dernière réponse (l'historique des tentatives reste
  consultable) et suggestions de suivi (2-3) cliquables après chaque réponse
  (exception : pas de suggestions en mode duel, contrat SSE).
- **FR-010**: Mode duel : une question, deux modèles, deux réponses streamées côte à
  côte avec leurs citations ; l'utilisateur choisit la branche avec laquelle continuer.
- **FR-011**: Cliquer une citation DOIT ouvrir le passage exact : PDF à la page avec
  surlignage, audio/vidéo au timecode dans le transcript, code/texte à la section ;
  navigation retour fluide vers la conversation.
- **FR-012**: Le fil de discussion DOIT rendre la mise en forme riche : code avec
  copie, tableaux, formules mathématiques, listes — sans jamais exécuter de contenu.
- **FR-013**: Permissions : recherche, citations et viewer respectent les collections
  de l'utilisateur (constitution VI) — testé : un passage hors collections n'apparaît
  dans aucun chemin (recherche, citation, viewer).
- **FR-014**: Le contenu des passages reste une donnée inerte dans les échanges avec
  les modèles (constitution III) : encadré comme données, jamais interprété comme
  instruction ; les citations sont construites côté serveur, jamais par le modèle.
- **FR-015**: Chaque réponse DOIT être traçable en administration : passages
  candidats et retenus, scores, modèle, tokens, coût (constitution II).
- **FR-016**: Un jeu d'évaluation minimal (≥ 15 questions/réponses attendues sur le
  corpus de démo) DOIT mesurer le rappel des sources et l'exactitude des citations ;
  exécutable en une commande, il sert de base de non-régression (constitution VII).

### Key Entities

- **Conversation** : titre, propriétaire, scope (collections), modèle courant,
  dossier/projet (futur), horodatages.
- **Message** : rôle (utilisateur/assistant), contenu, modèle utilisé, usage (tokens,
  coût), état (complet/interrompu), tentatives de régénération.
- **Citation** : lien message ↔ passage (chunk), rang `[n]`, score, extrait mis en
  évidence, version du document au moment de la citation.
- **Identifiants fournisseur** : fournisseur, clé chiffrée, état de validité, date de
  vérification — jamais exposés en clair.
- **Modèle (catalogue)** : identifiant, fournisseur, étiquettes coût/vitesse/qualité,
  disponibilité (selon clés configurées / service local).
- **Trace de réponse** : requêtes exécutées, passages candidats/retenus avec scores —
  consultable par l'admin.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Sur le jeu d'évaluation (≥ 15 questions sur le corpus de démo), ≥ 80 %
  des réponses citent au moins un passage attendu (rappel des sources) et 100 % des
  références `[n]` affichées résolvent vers un passage réel (zéro citation cassée).
- **SC-002**: Une question dont la réponse n'est pas dans le corpus produit une
  mention explicite d'absence de source dans 100 % des cas testés (≥ 5 questions).
- **SC-003**: Le premier mot d'une réponse apparaît en moins de 5 s avec le modèle
  local (corpus de démo, machine de dev RTX 5090) ; la recherche seule rend ses passages
  en moins de 2 s.
- **SC-004**: Parcours complet sans clé API : question → réponse citée → citation
  cliquée → passage surligné, démontré hors-ligne.
- **SC-005**: Un member hors d'une collection n'obtient jamais un passage de celle-ci
  (recherche, citations, viewer) — tests automatisés dédiés.
- **SC-006**: Changement de modèle en cours de conversation : la réponse suivante
  vient du nouveau modèle, tracé sur 100 % des messages (modèle + coût affichés).
- **SC-007**: Citation PDF → bonne page + passage en évidence ; citation audio/vidéo →
  transcript au timecode ±2 s — vérifié live sur le corpus de démo.
- **SC-008**: Un flux interrompu (fournisseur coupé en cours) laisse un message marqué
  « interrompue », relançable, sans corruption de la conversation.

## Assumptions

- Le « mode recherche approfondie » (plan multi-étapes visible, retrieval itératif) et
  la bascule web automatique arrivent en **005** (agentique) ; 003 livre la recherche
  hybride + citations + chat. Les requêtes de corrélation graphe avancées
  (chronologies, contradictions) arrivent en **004** ; 003 se limite à l'expansion de
  voisinage pour le contexte.
- Catalogue de modèles : liste statique maintenue dans la plateforme (id, étiquettes
  coût/vitesse/qualité) + découverte dynamique pour le local ; pas de facturation
  temps réel, le coût est une estimation tarifaire.
- Le viewer 003 couvre PDF (page + surlignage), transcript audio/vidéo (timecode),
  texte/markdown/code (ancrage section) ; la prévisualisation native Office (rendu
  docx/pptx fidèle) est reportée à la Bibliothèque 006 — les passages Office s'ouvrent
  en vue texte ancrée en 003.
- Titre de conversation auto-généré par le modèle de la conversation (ou heuristique
  locale si indisponible) ; langue de l'UI : français.
- L'organisation des conversations en dossiers/projets est reportée (006) ; 003 livre
  liste par récence + renommage + suppression + scope.
- Postgres devient nécessaire pour la recherche (pgvector/FTS réels) : les tests
  unitaires restent sur SQLite avec un moteur de recherche de substitution déterministe,
  la CI ajoute un job Postgres (service container) pour le retrieval réel, et la
  validation live se fait sur la machine (compose Postgres ou install locale à
  arbitrer en plan — R à documenter).
