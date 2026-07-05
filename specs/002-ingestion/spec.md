# Feature Specification: Ingestion multimodale

**Feature Branch**: `002-ingestion`

**Created**: 2026-07-05

**Status**: Draft

**Input**: User description: "Pipeline d'ingestion multimodale d'Omniscia — Phase 2 : toute forme de connaissance (documents bureautiques, images, audio, vidéo, code) entre dans la plateforme, est découpée intelligemment, indexée et consultable ; sources vivantes (dossier surveillé, Git, Google Drive) synchronisées en delta ; le tout fonctionne sans aucune clé API."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Déposer des documents et les retrouver ingérés (Priority: P1)

Un membre dépose des fichiers (PDF, Word, PowerPoint, Excel, Markdown, texte) dans une
de ses collections. Chaque fichier apparaît dans une file d'ingestion avec sa
progression, puis dans la Bibliothèque : métadonnées (titre, auteur, dates, langue),
structure préservée (sections, pages, tableaux) et découpage en passages consultables.
Un PDF scanné (sans texte) est reconnu optiquement et devient requêtable.

**Why this priority**: c'est la porte d'entrée de toute la valeur produit — sans
ingestion fiable des formats bureautiques, rien d'autre n'existe.

**Independent Test**: uploader un lot mixte (dont un PDF scanné et un fichier avec
tableaux), suivre la file jusqu'à complétion, ouvrir chaque document dans la
Bibliothèque et vérifier métadonnées, sections, tableaux intacts et passages.

**Acceptance Scenarios**:

1. **Given** une collection dont je suis membre, **When** je dépose 5 fichiers de
   formats différents, **Then** chacun apparaît dans la file avec un état (en attente /
   en cours / terminé / échec) et une progression, sans que je doive rester sur la page.
2. **Given** un PDF scanné sans couche texte, **When** il est ingéré, **Then** son texte
   est extrait par reconnaissance optique et ses passages sont consultables.
3. **Given** un document contenant des tableaux et une hiérarchie de titres, **When**
   il est découpé, **Then** aucun tableau n'est coupé en deux et chaque passage connaît
   sa section et sa page d'origine.
4. **Given** un fichier corrompu au milieu d'un lot, **When** l'ingestion s'exécute,
   **Then** ce fichier passe en échec avec une cause lisible et les autres aboutissent.

---

### User Story 2 - Ingérer images, audio et vidéo (Priority: P2)

Un membre dépose des images (captures, schémas, photos), des enregistrements audio
(réunions) et des vidéos. Les images deviennent requêtables (texte reconnu +
description) ; l'audio est transcrit avec horodatage et distinction des locuteurs ; la
vidéo est transcrite et découpée en scènes décrites, chaque passage pointant son
timecode pour y revenir directement.

**Why this priority**: c'est la promesse « multimodale » du produit ; s'appuie sur la
mécanique de la story 1.

**Independent Test**: déposer une image avec du texte, un audio de quelques minutes à
deux voix et une courte vidéo ; vérifier texte reconnu + description, transcription
horodatée avec locuteurs, scènes décrites avec timecodes dans le détail du document.

**Acceptance Scenarios**:

1. **Given** une image contenant du texte, **When** elle est ingérée, **Then** son texte
   reconnu et une description en langage naturel sont consultables.
2. **Given** un enregistrement à deux locuteurs, **When** il est transcrit, **Then**
   chaque segment porte un horodatage et un locuteur distinct.
3. **Given** une vidéo, **When** elle est ingérée, **Then** ses passages portent des
   timecodes de début/fin permettant le retour direct au moment correspondant.

---

### User Story 3 - Connecter des sources vivantes (Priority: P3)

L'administrateur configure des sources qui alimentent la plateforme en continu : un
dossier local surveillé, un dépôt Git (le code est découpé par unité logique —
fonctions, classes — et les README/documents du dépôt sont ingérés), un Google Drive.
La console des connecteurs montre l'état de chaque source (dernière synchronisation,
volumétrie, erreurs), permet une synchronisation manuelle et une planification. Les
synchronisations sont incrémentales : seul ce qui a changé est retraité.

**Why this priority**: transforme l'outil d'« upload manuel » en base de connaissances
vivante ; dépend des stories 1-2 pour le traitement.

**Independent Test**: configurer un dossier surveillé et un dépôt Git local ; ajouter,
modifier puis supprimer un fichier ; vérifier que chaque changement est répercuté sans
retraiter le reste ; consulter statut/erreurs dans la console.

**Acceptance Scenarios**:

1. **Given** un dossier surveillé configuré, **When** j'y ajoute un fichier, **Then**
   il est ingéré automatiquement dans la collection cible de la source.
2. **Given** un dépôt Git connecté, **When** un commit modifie 2 fichiers sur 200,
   **Then** seuls ces 2 fichiers sont retraités et le document modifié gagne une
   nouvelle version (l'historique reste consultable).
3. **Given** une source en erreur (chemin disparu, accès refusé), **When** je consulte
   la console, **Then** l'erreur est visible avec sa cause et la source peut être
   relancée après correction.
4. **Given** un fichier supprimé à la source, **When** la synchronisation passe,
   **Then** le document est marqué retiré (plus servi, historique conservé).

---

### User Story 4 - Déduplication et enrichissement (Priority: P4)

Le même document arrivé par deux chemins (upload + Drive) n'existe qu'une fois, avec
ses deux localisations visibles. Les quasi-doublons sont détectés et écartés des
résultats. Si un modèle de langage est configuré, chaque passage est enrichi (résumé,
entités nommées, thèmes) — sans modèle configuré, l'ingestion aboutit à l'identique,
simplement sans ces enrichissements.

**Why this priority**: qualité du corpus ; améliore tout l'aval mais rien ne casse sans.

**Independent Test**: ingérer le même fichier via deux sources → un seul document, deux
localisations ; ingérer une variante quasi identique → marquée doublon ; comparer un
passage avec et sans enrichissement activé.

**Acceptance Scenarios**:

1. **Given** un fichier identique déposé via deux sources, **When** le second arrive,
   **Then** aucun nouveau document n'est créé : le document canonique gagne une
   localisation supplémentaire.
2. **Given** aucun modèle de langage configuré, **When** un lot est ingéré, **Then**
   l'ingestion aboutit intégralement (aucun échec lié à l'enrichissement).
3. **Given** un modèle configuré, **When** un passage est enrichi, **Then** résumé,
   entités et thèmes sont visibles dans le détail du document.

---

### Edge Cases

- Format non supporté ou extension trompeuse → échec propre du document avec cause,
  jamais de blocage de file.
- Fichier très volumineux (> limite configurée, défaut 500 Mo) → refus immédiat à
  l'entrée avec message clair.
- Audio sans parole / vidéo sans piste audio → document ingéré avec ce qui existe
  (scènes seules), signalé, pas d'échec.
- Interruption (redémarrage machine) pendant l'ingestion → les travaux en cours
  reprennent ou repassent en file, aucun document à moitié indexé (tout-ou-rien par
  document).
- Service d'analyse locale indisponible → les travaux attendent en file avec état
  visible, aucun n'est perdu.
- Deux synchronisations simultanées de la même source → une seule s'exécute.
- Suppression d'une collection → ses documents ne sont plus servis (conformité
  permissions 001).
- Archive Git énorme au premier clone → progression visible, reprise possible.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Les membres DOIVENT pouvoir déposer des fichiers dans une collection dont
  ils sont membres — formats : PDF, Word, PowerPoint, Excel, Markdown, texte, images
  (PNG/JPEG/WebP), audio (MP3/WAV/M4A), vidéo (MP4/MKV/WebM). Taille max configurable.
- **FR-002**: Toute ingestion DOIT être asynchrone et suivable : états en attente / en
  cours / terminé / échec, progression, cause d'échec lisible, relance manuelle d'un
  document en échec ; la file survit à un redémarrage.
- **FR-003**: L'extraction DOIT préserver la structure : hiérarchie de titres, pages,
  tableaux entiers, notes de présentateur, textes alternatifs, métadonnées (auteur,
  dates, langue) ; reconnaissance optique en repli quand un document n'a pas de couche
  texte ; transcription horodatée avec locuteurs pour l'audio ; scènes horodatées et
  décrites pour la vidéo ; découpage du code par unité logique.
- **FR-004**: Le découpage en passages DOIT respecter la structure (jamais couper un
  tableau ni un bloc de code ; taille cible 300–800 mots-jetons, chevauchement
  configurable) et chaque passage DOIT porter : section, page ou timecode, langue.
- **FR-005**: L'indexation d'un document DOIT être tout-ou-rien : passages, index
  sémantique, index lexical et entités sont publiés ensemble ou pas du tout.
- **FR-006**: L'ingestion complète DOIT fonctionner sans aucune clé API ni connexion
  sortante (traitement 100 % local).
- **FR-007**: L'enrichissement (résumé, entités nommées, thèmes, questions types) DOIT
  être optionnel : activé si un modèle de langage est configuré, jamais bloquant sinon.
- **FR-008**: Un contenu strictement identique arrivé par plusieurs sources DOIT
  produire un seul document canonique avec toutes ses localisations ; les
  quasi-doublons sont détectés **au niveau du passage** (similarité ≥ seuil dans la
  même collection) : marqués et écartés des résultats servis, le document reste
  consultable. *(Amendé post-analyse I1 : le marquage document entier n'apporte rien
  de plus au retrieval, qui consomme des passages.)*
- **FR-009**: Une modification à la source DOIT créer une nouvelle version du document
  (historique consultable, seule la dernière servie) ; une suppression à la source DOIT
  retirer le document du service sans effacer l'historique.
- **FR-010**: Les connecteurs livrés DOIVENT couvrir : upload manuel, dossier local
  surveillé, dépôt Git (premier clone + deltas par commit), Google Drive (autorisation
  par l'utilisateur, synchronisation delta). L'ajout d'un type de connecteur ne DOIT
  pas nécessiter de modifier le cœur de la plateforme.
- **FR-011**: La console des connecteurs DOIT permettre : création/configuration par
  formulaire, collection cible, statut, dernière synchronisation, volumétrie, erreurs,
  synchronisation manuelle, planification récurrente, mise en pause.
- **FR-012**: La Bibliothèque DOIT lister les documents visibles par l'utilisateur avec
  filtres (type, source, collection, date, état) et offrir un détail : métadonnées,
  localisations, versions, passages avec leur ancrage (section/page/timecode).
- **FR-013**: La visibilité DOIT suivre les collections (modèle 001) : un utilisateur ne
  voit dans la Bibliothèque, la file et les détails que ce qui appartient à ses
  collections ; vérifié par des tests dédiés.
- **FR-014**: Le contenu des documents ingérés DOIT être traité comme donnée inerte
  (constitution III) : aucun texte de document ne peut déclencher d'action ni être
  interprété comme instruction par les traitements d'enrichissement.

### Key Entities

- **Document** : identité canonique d'un contenu (empreinte), métadonnées, état de
  service ; possède des localisations et des versions.
- **Localisation** : présence d'un document dans une source (chemin, lien d'origine).
- **Version de document** : instantané daté du contenu ; porte les passages.
- **Passage (chunk)** : unité consultable — texte, ancrage (section/page/timecode),
  langue, enrichissements optionnels, indexé sémantiquement et lexicalement.
- **Entité nommée** : personne, organisation, projet, technologie… reliée aux passages
  qui la mentionnent (socle du graphe de connaissances, exploité en 004).
- **Source** : instance configurée d'un connecteur (type, paramètres, collection cible,
  planification) ; possède des exécutions de synchronisation journalisées.
- **Travail d'ingestion** : unité de traitement d'un document avec état, progression,
  erreurs, horodatages.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un lot mixte de 20 fichiers couvrant les 7 familles (`pdf`, bureautique,
  texte, image, audio, vidéo, code) et ≥ 10 formats de fichiers s'ingère sans
  intervention ; 100 % des documents sont consultables avec leurs passages ancrés.
  Les fichiers code sont uploadables directement (en plus de l'arrivée par Git).
- **SC-002**: L'ingestion d'un lot complet aboutit machine hors-ligne (zéro requête
  sortante), démontrable.
- **SC-003**: Un PDF scanné de 10 pages produit un texte requêtable couvrant chaque page.
- **SC-004**: Un audio de 10 minutes à deux voix est transcrit avec horodatages exacts
  à ±2 s et locuteurs distingués sur ≥ 90 % des segments.
- **SC-005**: Le même fichier déposé par deux chemins n'apparaît qu'une fois, avec ses
  deux localisations visibles.
- **SC-006**: Sur un dépôt de 200 fichiers, un commit touchant 2 fichiers ne retraite
  que 2 documents (mesuré), et la version précédente reste consultable.
- **SC-007**: Un membre hors d'une collection ne voit aucun de ses documents — file,
  Bibliothèque, détail — vérifié par tests automatisés.
- **SC-008**: Un fichier corrompu dans un lot de 10 laisse 9 succès et 1 échec
  documenté ; sa relance après correction aboutit.
- **SC-009**: Après un redémarrage à chaud pendant un lot, aucun travail n'est perdu ni
  aucun document servi à moitié.

## Assumptions

- Google Drive : l'administrateur fournit ses propres identifiants d'application OAuth
  (documenté) ; la plateforme n'embarque aucun secret. Ce connecteur est livrable en
  dernier ; sa validation de bout en bout dépend d'un compte de test disponible.
- Limite de taille par fichier configurable, défaut 500 Mo ; formats d'archive (zip)
  hors périmètre 002.
- E-mails, Confluence, SharePoint, crawler web : hors périmètre (feature 005).
- Langues cibles de l'extraction : français et anglais.
- La recherche (interrogation des index) n'est PAS dans cette feature : 002 rend le
  corpus consultable par navigation ; 003 l'interrogera. Les index sémantique/lexical
  sont néanmoins alimentés dès 002 (SC-001) pour être vérifiables.
- Les fixtures de test sont synthétiques et versionnées ; aucun document personnel réel
  n'entre dans le dépôt (constitution, contraintes transverses).
- Diarisation (SC-004 « locuteurs ») : suppose les poids pyannote pré-téléchargés une
  fois (token Hugging Face gratuit, licence à accepter — téléchargement uniquement,
  compatible SC-002 : l'inférence reste 100 % locale). Sans les poids : transcription
  horodatée sans locuteurs, signalée, jamais bloquante.
- Service d'analyse indisponible au-delà des reprises réseau du client : le document
  passe en échec **relançable** (FR-002) — la file n'attend pas indéfiniment.
- « Volumétrie » de la console des connecteurs = nombre de fichiers (découverts,
  ingérés, inchangés, retirés, échecs) par synchronisation.
- Premier clone d'un dépôt Git énorme : atténué par le clone superficiel ; la reprise
  fine d'un clone interrompu n'est pas gérée en 002 (relance = re-clone).
