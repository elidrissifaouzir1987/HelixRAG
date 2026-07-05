# Implementation Plan: Recherche web agentique & connecteurs restants

**Branch**: `005-web-agentique` | **Date**: 2026-07-05 | **Spec**: [spec.md](spec.md)

## Summary

`websearch/` dans core (interface + SearXNG + Brave + fetch/extraction trafilatura),
fusion web dans le chat (citations origin=web avec URL, chunk_id devient nullable —
migration 0005), outil web du deep search (opt-in), 4 connecteurs (crawler httpx +
robots, RSS feedparser, SharePoint Graph client-credentials, Confluence Cloud API),
réglages admin + interrupteur web par conversation.

## Technical Context

**Nouvelles deps core** : trafilatura (extraction article), feedparser (RSS/Atom),
msal (SharePoint client credentials). Le crawler et Confluence utilisent httpx
(présent). Frontend : aucune dep nouvelle.

**Storage — migration 0005** : `citations.chunk_id` devient NULLABLE ;
`citations.origin` enum internal|web (défaut internal) ; `citations.url` str(1024)?,
`citations.web_title` str(300)?, `citations.site` str(200)? ; `conversations.web_enabled`
bool défaut false ; table `app_settings` (clé/valeur JSON) — les réglages web éditables
admin y vivent (autoritaires), les Settings env ne sont que les défauts techniques. `answer_traces` : les requêtes web s'ajoutent au JSON existant
(pas de colonne).

**Settings** : web_search_provider (none|searxng|brave, défaut none), searxng_url?,
web_confidence_threshold (défaut 0,15 — si top rerank < seuil ET web actif → bascule),
web_max_results=5, web_fetch_timeout_s=10, web_max_page_chars=20000,
crawler_max_pages=100.

**Testing** : tous les appels réseau MOCKÉS en unitaire (respx/monkeypatch httpx) ;
crawler/RSS testés live sur un serveur HTTP local éphémère (fixtures HTML + robots.txt
+ flux) — 100 % local ; SearXNG/Brave : mocks + validation live selon disponibilité
(instance publique/clé) documentée non bloquante ; SP/Confluence mocks exhaustifs.

## Constitution Check

| Principe | Impact 005 | Statut |
|---|---|---|
| I. Local-first | Web = opt-in par conversation, défaut OFF, aucune dépendance pour le local ; SC-002 zéro requête vérifié par la trace | ✅ |
| II. Citations | Citations web = URL/titre/site persistés, origine distinguée dans les données et l'UI | ✅ |
| III. Contenu = donnée | Pages web : extraction texte principal, blocs de données inertes dans les prompts (mêmes règles que les chunks) | ✅ |
| IV. Interfaces | `WebSearchProvider` (interface + 2 impls) ; fetch derrière helper unique | ✅ |
| V. Plugins | 4 connecteurs via le protocole existant, zéro modification du cœur | ✅ |
| VI. Permissions | Connecteurs → collections (inchangé) ; le web n'expose rien du corpus | ✅ |
| VII. Qualité | Mocks réseau exhaustifs, crawler/RSS live locaux, éval non régressée | ✅ |

## Project Structure

```text
packages/core/src/helixrag_core/websearch/
├── provider.py        # WebSearchProvider (interface) + résultats typés + build_from_settings
├── searxng.py brave.py
└── fetch.py           # httpx + trafilatura : fetch_page → titre/texte propre borné
packages/core/src/helixrag_core/chat/web_fusion.py   # bascule confiance + fusion passages internes/web
packages/core/src/helixrag_core/connectors/{crawler.py, rss.py, sharepoint.py, confluence.py}
apps/api : migration 0005 ; routers/settings_web.py (admin) ; conversations PATCH web_enabled
apps/web : interrupteur « Web » (en-tête conversation), badges/section Web du panneau
sources, bouton « Étendre au web », réglages admin (fournisseur + seuil)
```

**Décisions** :
- R1 **Bascule** : après rerank, si top_score < web_confidence_threshold ET
  conversation.web_enabled ET provider configuré → recherche web (requête = question
  reformulée si dispo, sinon brute), fetch top-N pages en parallèle (timeouts),
  passages web = pseudo-passages numérotés à la suite des internes dans le MÊME
  prompt (blocs de données étiquetés source web). « Étendre au web » = renvoi du
  message avec `force_web: true`.
- R2 **Citations web** : construites serveur comme les internes ([n] → passage web),
  persistées avec origin/url/titre/site, chunk_id NULL ; le viewer ne s'applique pas
  (lien externe).
- R3 **Crawler** : BFS borné (profondeur, domaine(s), plafond pages),
  urllib.robotparser, dédup URL canonique, delta = hash de contenu extrait (le hash
  document existant fait le reste) ; contenu → markdown simple (titre + texte
  trafilatura) ingéré comme .md.
- R4 **SharePoint** : Graph API client credentials (msal), drives/{id}/root delta ;
  fichiers binaires → pipeline normal (mêmes extensions supportées). **Confluence** :
  Cloud REST v2, pages d'un espace, body.storage → texte structuré (titres → sections),
  delta par version. Tests 100 % mockés (pattern gdrive 002).
- R5 **SSE** : événement `web_search {status: searching|done|unavailable, queries,
  results}` avant `citations` quand la bascule joue (clients existants ignorent les
  événements inconnus).

## Complexity Tracking

Aucune violation — section vide.
