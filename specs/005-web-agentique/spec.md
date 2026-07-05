# Feature Specification: Recherche web agentique & connecteurs restants

**Feature Branch**: `005-web-agentique`

**Created**: 2026-07-05

**Status**: Draft

**Input**: User description: "Phase 5 : quand le corpus interne ne suffit pas, compléter par le web — avec fusion des deux origines clairement distinguées dans les citations — et brancher les dernières sources vivantes : crawler web ciblé, flux RSS, SharePoint, Confluence."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Étendre une réponse au web (Priority: P1)

L'utilisateur pose une question dont la réponse n'est pas (ou plus) dans son corpus.
Si la confiance du retrieval est basse — ou sur demande explicite (« Étendre au
web ») — la plateforme effectue une recherche web, lit les meilleures pages et
répond en fusionnant les deux origines : les citations internes gardent leur ancrage
habituel, les citations web affichent le site, le titre de page et un lien qui
s'ouvre dans un nouvel onglet. Les deux origines sont **visuellement distinctes** et
jamais confondues. Sans fournisseur de recherche configuré, la fonction est
proprement indisponible et le comportement local reste inchangé.

**Why this priority**: c'est la promesse « complète sa connaissance via Internet » du
produit ; tout le reste de la feature (connecteurs) enrichit le corpus, celle-ci
comble ses trous en direct.

**Independent Test**: question d'actualité hors corpus avec le web activé → réponse
citée avec ≥ 1 source web (badge distinct, lien) ; la même question web désactivé →
« aucune source » ; question interne classique → aucun appel web (le seuil ne se
déclenche pas).

**Acceptance Scenarios**:

1. **Given** le web configuré et une question hors corpus, **When** la confiance
   interne est sous le seuil, **Then** la recherche web se déclenche automatiquement,
   le fil le signale (« recherche web… »), et la réponse cite des sources web
   distinctes des internes (badge, site, lien nouvel onglet).
2. **Given** une réponse interne « aucune source », **When** je clique « Étendre au
   web », **Then** la question est rejouée avec le web et la nouvelle réponse fusionne
   les origines.
3. **Given** une question dont la réponse interne est confiante, **When** je la pose,
   **Then** AUCUNE requête web ne part (vie privée par défaut, seuil non atteint).
4. **Given** aucun fournisseur web configuré, **When** la confiance est basse,
   **Then** la réponse reste « aucune source » avec la mention que la recherche web
   n'est pas configurée ; rien ne casse.
5. **Given** une réponse fusionnée, **Then** le panneau sources sépare « Corpus » et
   « Web », et la traçabilité admin enregistre les requêtes web émises.

---

### User Story 2 - Surveiller des sites et des flux (Priority: P2)

L'administrateur ajoute deux nouveaux types de sources : un **crawler ciblé** (URL de
départ, profondeur et domaine bornés, respect de robots.txt) et un **flux RSS/Atom**
(les nouveaux billets sont ingérés à chaque synchronisation). Les pages deviennent
des documents ordinaires (chunking, entités, citations) avec leur URL comme
localisation ; les synchronisations sont incrémentales.

**Why this priority**: transforme la veille (docs produits, blogs, notes de version)
en connaissance interrogeable ; réutilise toute la mécanique connecteurs existante.

**Independent Test**: crawler sur un petit site de test (3 pages liées, une exclue
par robots.txt) → 3 documents, la page interdite absente ; re-sync sans changement →
0 retraitement ; flux RSS de test → billets ingérés, nouveau billet au re-sync →
1 seul nouveau document.

**Acceptance Scenarios**:

1. **Given** un crawler configuré (URL, profondeur 2, même domaine), **When** la
   synchronisation tourne, **Then** seules les pages du domaine dans la profondeur
   sont ingérées, robots.txt respecté, contenu principal extrait proprement (sans
   menus/pubs).
2. **Given** une page modifiée depuis la dernière synchro, **When** je resynchronise,
   **Then** seule cette page est retraitée (nouvelle version du document).
3. **Given** un flux RSS, **When** un nouveau billet paraît, **Then** la synchro
   suivante l'ingère (et lui seul) ; les billets gardent leur lien d'origine.
4. **Given** un site inaccessible, **Then** le run est en erreur lisible et les
   documents déjà ingérés restent servis.

---

### User Story 3 - Connecter SharePoint et Confluence (Priority: P3)

L'administrateur connecte un site SharePoint (via les identifiants d'application de
son organisation) ou un espace Confluence (URL + jeton) : les documents et pages
arrivent dans une collection dédiée, avec synchronisation incrémentale et versions,
comme toute autre source.

**Why this priority**: sources d'entreprise majeures ; même contrat `Connector`,
valeur immédiate pour un déploiement pro. Testable en mocks, validation live
tributaire de comptes.

**Independent Test**: (mocks API) découverte d'une bibliothèque SharePoint simulée →
documents ingérés ; delta simulé → seul le fichier modifié repasse ; Confluence :
pages d'un espace → documents avec ancrage titre/section.

**Acceptance Scenarios**:

1. **Given** des identifiants SharePoint valides, **When** la source se synchronise,
   **Then** les fichiers de la bibliothèque deviennent des documents (mêmes familles
   de formats que l'upload) avec leur URL SharePoint en localisation.
2. **Given** un espace Confluence, **When** la source se synchronise, **Then** chaque
   page devient un document structuré (titres/sections préservés).
3. **Given** des identifiants invalides ou expirés, **Then** le run échoue avec un
   message actionnable, sans exposer les secrets.

---

### Edge Cases

- Fournisseur web en panne ou quota épuisé → la réponse continue en interne seul,
  avec signalement discret (« recherche web indisponible ») ; jamais d'échec du chat.
- Contenu web = donnée inerte (constitution III) : une page contenant des
  instructions n'influence pas le système ; le HTML est nettoyé, seuls titre/texte
  principal sont exploités.
- Page web énorme ou binaire → tronquée/ignorée proprement ; timeout par page borné.
- Crawler : boucles de liens, redirections hors domaine, pages dupliquées (le hash
  de contenu déduplique déjà) ; plafond global de pages par run.
- RSS : flux malformé → erreur lisible du run ; entrées sans date → ordonnées par
  découverte.
- Recherche web en mode approfondi : le web devient un outil du plan UNIQUEMENT si
  activé pour la conversation (jamais implicite).
- Les résultats web ne sont PAS persistés comme documents (éphémères, cités avec URL) ;
  seule la citation (URL, titre, extrait) est conservée dans la conversation.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Une interface de fournisseur de recherche web DOIT supporter au moins
  deux implémentations (service auto-hébergeable et API commerciale) configurables en
  admin ; aucune n'est requise pour le fonctionnement local (constitution I).
- **FR-002**: Déclenchement : automatique quand la confiance interne est sous un
  seuil configurable ET que la conversation a le web activé ; toujours disponible
  manuellement (« Étendre au web ») ; jamais d'appel web sans l'un des deux.
- **FR-003**: La réponse fusionnée DOIT distinguer chaque citation par origine
  (`internal` avec ancrage habituel ; `web` avec URL, titre, site) — visuellement et
  dans les données ; une citation web cliquée ouvre l'URL dans un nouvel onglet.
- **FR-004**: Les pages web exploitées DOIVENT être réduites à leur contenu principal
  (extraction propre), traitées comme données inertes (constitution III), tronquées et
  bornées en temps ; les requêtes web émises sont tracées (admin).
- **FR-005**: Les résultats web sont éphémères : cités dans la conversation (URL,
  titre, extrait persistés dans la citation) mais jamais transformés en documents du
  corpus.
- **FR-006**: Le mode recherche approfondie gagne un outil « web » disponible
  uniquement si le web est activé pour la conversation.
- **FR-007**: Connecteur **crawler** : URL(s) de départ, profondeur max, restriction
  au(x) domaine(s), plafond de pages, respect de robots.txt, extraction du contenu
  principal, delta par hash/en-têtes ; suppression d'une page → localisation retirée.
- **FR-008**: Connecteur **RSS/Atom** : ingestion des entrées (titre, contenu, lien,
  date), délta par identifiant d'entrée, lien d'origine en localisation.
- **FR-009**: Connecteur **SharePoint** : bibliothèques de documents via identifiants
  d'application (client credentials), delta incrémental, mêmes familles de formats que
  l'upload ; secrets chiffrés (Fernet), jamais exposés.
- **FR-010**: Connecteur **Confluence** : pages d'un espace (API + jeton), structure
  titres/sections préservée, delta par version de page.
- **FR-011**: Tous les nouveaux connecteurs passent par le protocole existant
  (découverte automatique, formulaire généré, runs journalisés, permissions
  collections) — zéro modification du cœur.
- **FR-012**: Réglages admin : fournisseur web (choix + clé/URL), seuil de bascule,
  activation du web par conversation (défaut : désactivé — vie privée d'abord).

### Key Entities

- **Citation web** : extension de la citation existante — origine, URL, titre, site,
  extrait ; sans passage interne associé.
- **Requête web tracée** : requêtes émises, fournisseur, nombre de résultats,
  pages lues — dans la trace admin de la réponse.
- **Sources crawler/RSS/SharePoint/Confluence** : instances du connecteur existant
  (config + curseur spécifiques).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Question hors corpus avec web activé → réponse citant ≥ 1 source web
  (badge distinct, URL cliquable) en < 30 s — vérifié live.
- **SC-002**: Question interne confiante → **zéro** requête web émise (vérifié par la
  trace) ; web désactivé → zéro requête web quelle que soit la confiance.
- **SC-003**: « Étendre au web » depuis une réponse « aucune source » produit une
  réponse fusionnée en < 30 s — vérifié live.
- **SC-004**: Crawler de test (3 pages + 1 interdite robots.txt) : 3 documents, 0
  interdit, re-sync sans changement = 0 retraitement — vérifié live sur serveur local.
- **SC-005**: RSS de test : N entrées → N documents ; +1 entrée → +1 document —
  vérifié live.
- **SC-006**: SharePoint et Confluence : cycles découverte/delta/erreurs couverts par
  tests (mocks API complets) ; secrets jamais présents dans logs/réponses (testé).
- **SC-007**: Permissions et éval RAG non régressées (tests existants verts) ; le
  panneau sources sépare corpus et web dans 100 % des réponses fusionnées.

## Assumptions

- Fournisseurs v1 : SearXNG (URL d'instance configurable — auto-hébergée en compose,
  ou toute instance de confiance) et Brave Search API (clé admin). La validation live
  utilisera une instance SearXNG publique de confiance ou une clé fournie —
  documenté, la disponibilité d'un compte n'est pas bloquante pour le merge (mocks
  complets par ailleurs).
- L'activation du web est PAR conversation (interrupteur près du sélecteur de
  modèle), désactivée par défaut ; le seuil de confiance réutilise le score de rerank
  existant.
- SharePoint v1 = bibliothèques de documents via Microsoft Graph en client
  credentials (app enregistrée par l'admin) ; pas de délégation utilisateur ni de
  mapping ACL fin (permissions v1 = collection cible, constitution VI).
- Confluence v1 = Cloud (API v2, jeton API) ; le rendu storage est converti en texte
  structuré.
- Live SharePoint/Confluence tributaire de comptes (comme Drive en 002) — mocks
  exhaustifs exigés à la place.
