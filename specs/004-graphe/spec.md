# Feature Specification: Corrélation par graphe de connaissances

**Feature Branch**: `004-graphe`

**Created**: 2026-07-05

**Status**: Draft

**Input**: User description: "Phase 4 : corréler les connaissances entre les sources — explorer visuellement les entités (personnes, organisations, projets, technologies) et leurs liens, répondre aux questions transverses (chronologies, contradictions, cartographies), et donner au chat un mode recherche approfondie qui exploite ces corrélations."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Explorer le graphe de connaissances (Priority: P1)

Un membre ouvre l'écran Graphe : les entités de son corpus (personnes, organisations,
projets, technologies…) et les documents apparaissent en graphe interactif — couleur
par type, taille selon l'importance (nombre de liens). Il zoome, filtre (type
d'entité, collection, recherche par nom), clique un nœud : un panneau latéral montre
les détails, les passages qui le mentionnent et les documents liés, avec navigation
directe vers la Bibliothèque ou une question pré-remplie dans le Chat.

**Why this priority**: c'est la matérialisation visible de la corrélation — la valeur
« carte de vos connaissances » promise par le produit ; les requêtes transverses (US2)
s'y branchent.

**Independent Test**: corpus démo enrichi → l'écran affiche entités + documents ;
filtrer par type « personne » ne laisse que les personnes ; cliquer « Alice Martin »
liste ses passages et documents ; le bouton « Voir dans la Bibliothèque » ouvre le bon
document.

**Acceptance Scenarios**:

1. **Given** un corpus enrichi, **When** j'ouvre le Graphe, **Then** entités et
   documents s'affichent (couleur par type, taille par degré) et la navigation
   zoom/déplacement est fluide.
2. **Given** le graphe affiché, **When** je filtre par type ou par collection ou par
   nom, **Then** seul le sous-graphe correspondant reste visible.
3. **Given** un nœud entité cliqué, **Then** le panneau montre type, alias, passages
   qui le mentionnent (avec ancrage) et documents liés, chacun cliquable.
4. **Given** un member limité à la collection A, **When** il ouvre le Graphe, **Then**
   seuls les entités et documents issus de A apparaissent — jamais rien de B (même si
   une entité existe aussi en B, ses passages de B restent invisibles).
5. **Given** un corpus jamais enrichi (aucune entité), **Then** un état vide explique
   la situation et propose de lancer l'extraction d'entités (US4).

---

### User Story 2 - Poser des questions transverses (corrélations) (Priority: P2)

Depuis le panneau d'un nœud ou l'écran Graphe, l'utilisateur lance des requêtes de
corrélation : **chronologie** d'une entité (tous les documents/passages qui la
concernent, ordonnés dans le temps), **carte** d'une entité (son voisinage à 1-2
niveaux), **documents liés** à un document (entités partagées, versions, co-mentions),
et **contradictions** d'un document (passages d'autres documents qui affirment
l'inverse — détectés par similarité forte + jugement du modèle, matérialisés pour ne
pas recalculer).

**Why this priority**: ce sont les questions impossibles avec une recherche classique
(« chronologie du projet X à travers les sources », « qu'est-ce qui contredit ce
rapport ? ») — le différenciateur produit.

**Independent Test**: corpus démo contenant deux documents contradictoires (dates
différentes pour le même événement) → contradictions(document) remonte la paire ;
timeline(« Omniscia ») ordonne les passages par date ; related(compte-rendu) remonte
les documents partageant ses entités.

**Acceptance Scenarios**:

1. **Given** une entité, **When** je demande sa chronologie, **Then** les passages qui
   la mentionnent sont listés par ordre temporel (date du document/source), chaque
   entrée cliquable vers son passage.
2. **Given** un document, **When** je demande ses contradictions, **Then** les paires
   de passages en désaccord apparaissent côte à côte avec la raison du désaccord ;
   une paire jugée non contradictoire n'apparaît pas.
3. **Given** un document, **When** je demande les documents liés, **Then** la liste est
   triée par force du lien (entités partagées, version, co-mentions) avec explication.
4. **Given** un member, **When** il lance ces requêtes, **Then** les résultats ne
   sortent jamais de ses collections.
5. **Given** une entité sans aucune relation, **Then** la réponse est un état vide
   propre (pas une erreur).

---

### User Story 3 - Recherche approfondie dans le chat (Priority: P3)

L'utilisateur active le mode « Recherche approfondie » pour une question complexe. Le
fil affiche un **plan** en étapes visibles ; la plateforme enchaîne plusieurs
recherches et requêtes de corrélation (chronologie, liés, carte d'entité), montre sa
progression étape par étape, puis livre une **synthèse finale avec bibliographie**
(toutes les sources utilisées, dédupliquées). Le nombre d'étapes est plafonné et le
mode s'interrompt proprement.

**Why this priority**: transforme les corrélations en réponses rédigées ; s'appuie sur
US2 et le chat 003.

**Independent Test**: question transverse (« retrace l'historique du projet Omniscia
à travers toutes les sources ») en mode approfondi → plan affiché, ≥ 2 étapes de
recherche exécutées et visibles, synthèse citée avec bibliographie ≥ 3 sources
distinctes ; le mode standard reste inchangé.

**Acceptance Scenarios**:

1. **Given** le mode approfondi activé, **When** je pose une question, **Then** un plan
   d'étapes s'affiche avant la synthèse, chaque étape montrant son intitulé et son état.
2. **Given** la synthèse produite, **Then** elle est citée comme toute réponse (003) et
   se termine par une bibliographie dédupliquée des sources exploitées.
3. **Given** une recherche qui n'aboutit pas (aucune source), **Then** le plan le
   montre et la synthèse l'assume explicitement.
4. **Given** le plafond d'étapes atteint, **Then** la synthèse se fait avec ce qui est
   acquis, en le signalant.

---

### User Story 4 - Enrichir rétroactivement les entités (Priority: P4)

L'administrateur lance « Extraire les entités » sur une collection (ou tout le
corpus) : les documents ingérés sans enrichissement passent en file (progression
visible comme une ingestion) et le graphe se peuple. Sans modèle de langage configuré,
une extraction heuristique locale (noms propres récurrents) fournit une base ; avec un
modèle, l'extraction est de meilleure qualité (types fiables).

**Why this priority**: le corpus existant (ingéré en 002 sans LLM configuré) doit
pouvoir alimenter le graphe sans ré-ingestion complète.

**Independent Test**: corpus dont les documents n'ont aucune entité → lancer
l'extraction sur une collection → jobs visibles dans la file → le Graphe se peuple ;
relancer → seuls les documents non traités sont repris (idempotent).

**Acceptance Scenarios**:

1. **Given** des documents sans entités, **When** je lance l'extraction sur leur
   collection, **Then** des travaux apparaissent dans la file et le graphe se peuple à
   mesure.
2. **Given** aucun modèle configuré, **When** l'extraction tourne, **Then** elle
   aboutit quand même (mode heuristique local) et l'écart de qualité est documenté.
3. **Given** une extraction déjà faite, **When** je relance, **Then** les documents
   déjà enrichis ne sont pas retraités.

---

### Edge Cases

- Graphe très dense (> plafond d'affichage) → l'écran affiche les N nœuds les plus
  connectés avec bandeau « affinez les filtres » (jamais de gel du navigateur).
- Entités homonymes (deux « Martin » différents) → assumé en v1 : fusion par nom
  normalisé + type ; la séparation fine est hors périmètre.
- Contradiction candidate jugée « non contradictoire » par le modèle → mémorisée pour
  ne pas être rejugée à chaque appel.
- Détection de contradictions sans modèle configuré → indisponible, message clair
  (les autres corrélations restent 100 % locales).
- Recherche approfondie interrompue (stop utilisateur ou erreur d'étape) → synthèse
  partielle assumée ou message d'interruption, conversation intacte.
- Document supprimé/retiré → ses passages disparaissent du graphe et des corrélations.
- Deux extractions simultanées sur la même collection → la seconde est refusée
  (comme les syncs).
- Recherche approfondie et duel sont mutuellement exclusifs (409) — un seul mode
  spécial par message.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: L'écran Graphe DOIT afficher le sous-graphe des collections de
  l'utilisateur : nœuds entités (typés, taille selon le degré) et documents, arêtes
  typées (mentionne, co-occurre, écrit par, versionne, contredit).
- **FR-002**: Filtres combinables : type d'entité, collection, recherche par nom ;
  zoom/déplacement fluides ; au-delà d'un plafond configurable de nœuds, seuls les
  plus connectés s'affichent avec signalement.
- **FR-003**: Le clic sur un nœud DOIT ouvrir un panneau : détails (type, alias,
  degré), passages qui le mentionnent (ancrés, cliquables), documents liés, actions
  (chronologie, carte, question pré-remplie au Chat, ouvrir dans la Bibliothèque).
- **FR-004**: Requête **chronologie(entité)** : passages/documents mentionnant
  l'entité, ordonnés par date (métadonnée source, sinon date d'ingestion), groupés par
  document, chaque entrée résoluble vers son passage.
- **FR-005**: Requête **carte(entité)** : voisinage 1 à 2 niveaux avec poids des
  liens, exploitable par l'écran Graphe (focus) et par l'API.
- **FR-006**: Requête **liés(document)** : documents classés par force de lien
  (entités partagées pondérées, lien de version, co-mentions), avec explication du
  lien.
- **FR-007**: Requête **contradictions(document)** : candidats = paires de passages
  fortement similaires entre documents différents ; jugement par modèle configuré
  (contradictoire ou non + justification courte) ; résultat matérialisé (arête
  « contredit » ou verdict négatif mémorisé) ; sans modèle → fonction indisponible
  avec message clair.
- **FR-008**: Les corrélations DOIVENT être exposées par l'API ; les trois
  corrélations **locales** (chronologie, carte, liés) sont en plus utilisables comme
  outils du mode recherche approfondie. *(Amendé post-analyse I1 : `contradictions`
  exige un jugement LLM par paire et matérialise des arêtes — effets de bord et coût
  incompatibles avec une boucle d'outils automatique en v1 ; déclenchement explicite
  par l'utilisateur uniquement.)*
- **FR-009**: Mode recherche approfondie (par conversation, activable par message) :
  plan d'étapes visible et progressif dans le fil, étapes = recherches et corrélations
  plafonnées (nombre configurable), synthèse finale citée (règles 003) + bibliographie
  dédupliquée ; interruption propre.
- **FR-010**: Extraction rétroactive d'entités : déclenchable par collection ou globale
  (admin), idempotente (documents déjà enrichis ignorés), progression via la file
  d'ingestion existante ; avec modèle = extraction typée (règles FR-014 de 003 : le
  contenu reste une donnée inerte) ; sans modèle = heuristique locale (noms propres
  récurrents, type « autre »).
- **FR-011**: Permissions partout (constitution VI) : graphe, panneaux, corrélations
  et outils du mode approfondi ne DOIVENT jamais exposer un passage, un document ou
  une arête issus d'une collection non autorisée — testé, y compris le cas d'une
  entité présente dans deux collections dont une seule est autorisée.
- **FR-012**: Performance : le graphe reste interactif au plafond d'affichage ; les
  corrélations répondent en temps interactif sur le corpus labo.

### Key Entities

*(Réutilise le modèle 002 : entities, chunk_entities, graph_edges — pas de nouvelle
table majeure.)*

- **Arête « contredit »** : paire de passages (a, b), verdict (contradictoire ou non),
  justification courte, date de jugement — matérialisée pour éviter le recalcul.
- **Plan de recherche approfondie** : étapes (intitulé, outil invoqué, état, sources
  trouvées) attachées au message assistant — rejouable à la lecture de la conversation.
- **Travail d'extraction d'entités** : réutilise la file d'ingestion (type de travail
  dédié), idempotence par marqueur d'enrichissement au niveau version.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Sur le corpus démo enrichi, l'écran Graphe affiche les entités et
  documents attendus, et chaque filtre (type, collection, nom) réduit le graphe
  correctement — vérifié live.
- **SC-002**: `contradictions` détecte une contradiction plantée dans le corpus démo
  (deux documents avec des affirmations opposées) et ne remonte pas de faux positif
  sur ≥ 3 paires similaires-mais-compatibles — vérifié live avec modèle.
- **SC-003**: `chronologie` d'une entité du corpus démo ordonne correctement ≥ 3
  documents par date ; chaque entrée ouvre le bon passage.
- **SC-004**: Une recherche approfondie sur question transverse produit un plan ≥ 2
  étapes visibles et une synthèse citée avec bibliographie ≥ 3 sources distinctes,
  en moins de 2 minutes avec le modèle local.
- **SC-005**: Un member hors d'une collection ne voit AUCUN nœud/arête/passage issu de
  celle-ci (graphe, corrélations, outils) — tests automatisés dédiés, y compris le cas
  entité-partagée.
- **SC-006**: L'extraction rétroactive sur le corpus démo (sans LLM puis avec LLM)
  aboutit, est idempotente au second lancement, et peuple le graphe — vérifié live.
- **SC-007**: Avec le plafond d'affichage atteint (corpus synthétique dense), l'écran
  reste fluide et le signalement apparaît.

## Assumptions

- Résolution d'entités v1 = (nom normalisé, type) comme en 002 ; pas de
  désambiguïsation d'homonymes ni de fusion manuelle (reportées).
- Les dates de chronologie viennent de `documents.meta` (dates source si présentes)
  avec repli sur la date d'ingestion — précision documentée dans l'UI.
- Le jugement de contradiction utilise le modèle de la conversation ou, hors chat, le
  modèle d'enrichissement configuré ; c'est la seule corrélation qui EXIGE un modèle.
- Le mode approfondi reste dans le corpus interne (la bascule web = 005) ; ses outils
  sont les corrélations locales (chronologie, carte, liés) + la recherche hybride 003.
- Plafonds par défaut : 400 nœuds affichés, 6 étapes de recherche approfondie —
  configurables.
- L'extraction heuristique locale est volontairement simple (noms propres récurrents,
  bigrammes capitalisés, filtrage des mots vides) : elle amorce le graphe sans clé API,
  le modèle améliore ensuite.
