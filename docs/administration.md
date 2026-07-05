# Administration — Omniscia (HelixRAG)

Ce guide couvre l'exploitation quotidienne : comptes et rôles, collections,
fournisseurs LLM, recherche web, quotas, connecteurs, sauvegarde et traçabilité.
Toutes les actions d'administration passent par un compte de rôle `admin`.

---

## Comptes, rôles et collections

### Rôles

Trois rôles (RBAC simple, `UserRole`) :

| Rôle | Droits |
|---|---|
| `admin` | tout : administration, fournisseurs, quotas, création de collections, jeu de démo |
| `member` | usage complet (ingestion, chat, graphe) dans ses collections |
| `viewer` | lecture (chat/recherche) dans ses collections, sans ingestion |

Le **compte admin initial** est créé au démarrage depuis
`HELIXRAG_ADMIN_EMAIL` / `HELIXRAG_ADMIN_PASSWORD` (bootstrap). Les autres comptes
se gèrent ensuite dans l'administration.

### Collections & permissions

Le modèle de permissions est **par collection** : une source appartient à une
collection, et toute requête de retrieval filtre systématiquement
`chunks → documents → sources → collections` par les collections de l'utilisateur
(`collection_members(user_id, collection_id, role)`). Un utilisateur hors d'une
collection **ne voit rien** de son contenu (documents, fichiers, détails — testé).

Le hook `map_permissions()` des connecteurs est réservé à un durcissement ultérieur
(permissions fines par élément) ; en v1 il renvoie `{}` (visibilité = collection).

---

## Fournisseurs LLM (clés write-only)

Administration → Fournisseurs. Cinq implémentations : **Anthropic, OpenAI, Gemini,
Ollama, OpenAI-compatible générique**.

- Les clés sont **write-only** : `GET /providers` ne renvoie **jamais** la clé, mais
  seulement le statut (configuré / non configuré). Elles sont **chiffrées Fernet**
  au repos (`HELIXRAG_FERNET_KEY` requise pour en stocker).
- Un bouton **« Vérifier la connexion »** par fournisseur exécute un vrai appel de
  test (modèle léger : `claude-*`, `gpt-*`, `gemini-2.0-flash`…).
- **Ollama** ne requiert pas de clé : le catalogue de modèles est découvert depuis
  `HELIXRAG_OLLAMA_URL`. Le catalogue `GET /models` (accessible à tous) liste les
  modèles disponibles avec métadonnées coût/qualité affichées dans le sélecteur.

Le pipeline d'ingestion et le chat avec un modèle **local** fonctionnent **sans
aucune clé** : les clés ne servent que pour les modèles cloud et l'enrichissement
LLM pointé vers un provider cloud.

---

## Recherche web

Administration / Réglages → **Recherche web**. Deux fournisseurs :

- **SearXNG** (auto-hébergé, zéro clé) : renseigner l'URL de l'instance
  (`http://searxng:8080` en compose, `http://localhost:8888` depuis l'hôte).
- **Brave Search API** : la clé passe par le module credentials chiffré (provider
  `brave`), **jamais relue** ; le réglage n'expose que `has_brave_key`.

Comportement (opt-in, respect de la vie privée) : une question **couverte par le
corpus** ne déclenche **jamais** de sortie web. La bascule web n'intervient que sur
**corpus vide** (déclencheur par défaut) ou sur **consentement explicite** de
l'utilisateur (« Étendre au web » / `force_web`). Les citations web sont toujours
**distinctes** des citations internes. Un bouton **« Tester »** exécute une vraie
recherche et renvoie `{ok, results}`.

---

## Quotas d'usage (006)

Administration → tableau de bord.

- **Tableau de bord** : volumes (documents, passages, entités, conversations,
  utilisateurs), **coût cumulé par fournisseur et par modèle** (mois courant + total),
  taux de réponses « aucune source », top 10 documents cités, 20 dernières questions,
  et **santé des services** (API, ML, modèle local, file d'ingestion, sources en
  erreur). Les chiffres sont **calculés à la demande** sur les tables existantes.
  > Note : le taux « aucune source » compte les messages dont le texte est
  > exactement la réponse fixe sans source (`NO_SOURCE_ANSWER` dans
  > `chat/prompts.py`). Ne reformulez jamais ce texte sans migrer les messages
  > historiques, sinon l'indicateur se fausse silencieusement.
- **Quota mensuel de coût par utilisateur** (`users.monthly_cost_quota_usd`, défaut :
  illimité), réglable globalement et par utilisateur. Au dépassement, les requêtes
  vers les modèles **à coût non nul** sont refusées (`402`, message : quota, consommé,
  échéance) ; **les modèles locaux (coût 0) ne sont jamais bloqués**. Un **duel**
  local+payant est refusé côté payant seulement. Relever le quota **débloque
  immédiatement**.
- Le coût est un **coût estimé** (tarifs du catalogue) sur le mois calendaire — pas
  de facturation réelle ; réinitialisation implicite par le calcul mensuel.

---

## Connecteurs (sources)

Écran **Connecteurs** : créer une source (choisir un connecteur, remplir le
formulaire rendu depuis son `config_schema`), lancer une synchro, suivre la
progression et l'historique (`SourceRun` : volumétrie, erreurs, durée). Détails du
protocole et guide d'écriture : **[connecteurs.md](connecteurs.md)**.

Connecteurs livrés et leurs secrets :

| Connecteur | Champs clés | Secret (chiffré Fernet) |
|---|---|---|
| `upload` | — (dépôt manuel) | — |
| `folder` | `path`, `include_globs`, `exclude_globs` | — |
| `git` | `url`, `branch` | — (dépôts publics ou URL avec token) |
| `gdrive` | `client_id`, `client_secret` + **flux OAuth installed-app** (l'admin colle le code de consentement `oob` ; tokens échangés puis chiffrés) | tokens OAuth |
| `crawler` | `start_url`… (ressources publiques, respecte `robots.txt`) | — |
| `rss` | `feed_url` (flux public) | — |
| `sharepoint` | `tenant_id`, `client_id` + **`client_secret`** (app Azure AD, permissions Graph) | `client_secret` |
| `confluence` | `base_url`, `space_key`, `email` + **`api_token`** (auth basic) | `api_token` (`writeOnly`) |

Les erreurs d'authentification (`401`/`403`) donnent un message **actionnable** sans
jamais exposer le secret (testé : le secret n'apparaît pas dans les logs).

**Cycle de synchro** : chaque run appelle `changes(config, cursor)` ; le curseur est
persisté par source, les stats `{discovered, ingested, unchanged, removed, failed}`
sont journalisées. Un élément **absent** d'un `changes` ultérieur → document orphelin
passé à **`removed`** (suppression logique, historique préservé).

---

## Sauvegarde & restauration

Trois choses à sauvegarder de façon **cohérente** :

1. **La base** (métadonnées, vecteurs, FTS, graphe, credentials chiffrés) :
   - SQLite (dev) : le fichier `data/helixrag.sqlite3`.
   - Postgres (compose/prod) : `pg_dump` (inclure l'extension pgvector).
     ```bash
     pg_dump -U helixrag -d helixrag -Fc -f helixrag.dump
     ```
2. **Les blobs** (fichiers bruts + dérivés) : le répertoire `HELIXRAG_BLOB_DIR`
   (`./data/blobs` en natif, volume `blobdata` en compose).
3. **La clé Fernet** (`HELIXRAG_FERNET_KEY`) : **sans elle, les secrets chiffrés
   (clés LLM, tokens de connecteurs) sont irrécupérables**. La conserver hors de la
   sauvegarde de la base, dans un coffre.

> La base et les blobs doivent être sauvegardés **ensemble** : un chunk référence un
> blob par hash ; une restauration désynchronisée laisse des passages sans fichier.

---

## Traçabilité & audit

- **`audit_log`** : authentification, actions d'administration, apply de connecteurs,
  accès documents.
- **Traces admin d'une réponse** : chaque `message` conserve le modèle, le coût, les
  tokens, et l'ensemble des chunks candidats/retenus — le débogage retrieval est
  consultable en administration (endpoints `traces`).
- **Santé** : `GET /api/v1/health` et le tableau de bord exposent l'état des services,
  la profondeur de file et la dernière synchro par source.
