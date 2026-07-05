# Contrat REST/SSE — ajouts 005-web-agentique

## Conversations & chat

| Élément | Détail |
|---|---|
| `ConversationOut.web_enabled` / PATCH `{web_enabled}` | interrupteur web PAR conversation (défaut false) |
| POST messages : `force_web: bool` | « Étendre au web » — consentement explicite PONCTUEL : déclenche la recherche même si le corpus suffit ET même si `web_enabled=false` (le choix explicite prime) ; 409 `web_unavailable` UNIQUEMENT si aucun fournisseur n'est configuré |
| `CitationOut` étendu | `origin: "internal"\|"web"`, `url?`, `web_title?`, `site?` ; `chunk_id` null pour le web ; l'extrait réutilise la colonne `snippet` existante |
| Événement SSE `web_search` | `{status: "searching"\|"done"\|"unavailable", queries: [str], results?: int}` — émis avant `citations` quand la bascule joue |
| Deep search | outil `web` ajouté au plan UNIQUEMENT si `web_enabled` (plan_step.tool += "web") |

## Réglages web (admin)

| Méthode | Route | Corps/Réponse |
|---|---|---|
| GET | `/settings/web` | `{provider: "none"\|"searxng"\|"brave", searxng_url?, has_brave_key, confidence_threshold, max_results}` |
| PUT | `/settings/web` | même forme + `brave_api_key?` (write-only, Fernet) — 204 |
| POST | `/settings/web/test` | exécute une recherche de test → `{ok, results, provider}` |

Stockage : table `llm_credentials` réutilisée (provider "brave") + réglages en
`app_settings` clé/valeur (nouvelle table minimale, migration 0005) — PAS de variable
d'environnement pour ce qui est éditable en admin.

## Connecteurs (formulaires auto-générés — aucun endpoint nouveau)

| Slug | config_schema (champs clés) | cursor |
|---|---|---|
| `crawler` | start_urls[], max_depth (déf. 2), allowed_domains[] (déf. domaine des start), max_pages (déf. 100, plafonné settings), respect robots (toujours, non désactivable) | `{url_hashes: {url: content_hash}}` |
| `rss` | feed_url | `{seen_ids: [...]}` (borné aux 500 derniers) |
| `sharepoint` | tenant_id, client_id, site_url, drive_name? ; client_secret via credentials chiffrés | `{delta_link}` |
| `confluence` | base_url, space_key, email ; api_token via credentials chiffrés | `{page_versions: {id: version}}` |

Les secrets (client_secret, api_token) passent par le champ credentials chiffré des
sources (comme gdrive) : saisis dans le formulaire, jamais relus, expurgés (`••••`)
dans SourceOut.config.
