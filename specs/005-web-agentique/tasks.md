# Tasks: Recherche web agentique & connecteurs restants

**Input**: specs/005-web-agentique/ (spec, plan R1-R5, contracts/api.md)
**Tests**: réseau 100 % mocké en unitaire ; crawler/RSS live sur serveur HTTP local.

## Phase 1 : Foundational

- [ ] T001 Migration 0005 (citations.chunk_id nullable + origin/url/web_title/site ; conversations.web_enabled ; table app_settings clé/valeur) vérifiée `--sql` + modèles + Settings (web_confidence_threshold=0.15, web_max_results=5, web_fetch_timeout_s=10, web_max_page_chars=20000, crawler_max_pages=100)
- [ ] T002 websearch/provider.py (interface + WebResult + build_from_settings/app_settings) + searxng.py + brave.py + fetch.py (httpx + trafilatura, borné, erreurs propres) + tests mockés (respx/monkeypatch)
- [ ] T003 [P] Réglages : service app_settings + routers/settings_web.py (GET/PUT write-only Fernet pour brave, POST test) + tests RBAC

## Phase 2 : US1 — Fusion web dans le chat

- [ ] T004 chat/web_fusion.py : bascule R1 (top rerank < seuil ∧ web_enabled ∧ provider) OU force_web ; recherche → fetch top-N parallèle → pseudo-passages web étiquetés (blocs de données, constitution III) numérotés à la suite des internes ; événement SSE web_search ; requêtes tracées (answer_traces) + tests FakeWebProvider (bascule, pas-de-bascule SC-002, provider en panne → unavailable + interne seul)
- [ ] T005 Citations web (R2) : persistance origin/url/titre/site (chunk_id null), parsing [n] inchangé, MessageOut/CitationOut étendus + tests (zéro citation cassée y compris web)
- [ ] T006 Routes : PATCH conversations.web_enabled, POST messages force_web (409 si web indisponible), deep search outil web opt-in + tests
- [ ] T007 [P] UI : interrupteur « Web » dans l'en-tête de conversation (badge quand actif), indicateur « recherche web… » (événement web_search), section « Web » du panneau sources (badge origine, favicon/site, lien nouvel onglet), bouton « Étendre au web » sous une réponse sans source, réglages admin (fournisseur/seuil/test) + tests vitest
- [ ] T008 [US1] Vérification live : SC-001/SC-002/SC-003 (avec instance SearXNG configurée ou clé Brave si disponible — sinon mocks + note au rapport)

## Phase 3 : US2 — Crawler & RSS

- [ ] T009 connectors/crawler.py (R3 : BFS borné, robotparser, dédup URL canonique, delta hash contenu, contenu trafilatura → document .md, suppression → localisation retirée) + tests sur serveur HTTP local éphémère (fixtures 3 pages + robots.txt)
- [ ] T010 [P] connectors/rss.py (feedparser, delta seen_ids borné, entrée → document .md avec lien) + tests flux local
- [ ] T011 [US2] Vérification live locale : SC-004 (3 pages/1 interdite/idempotence) + SC-005 (RSS +1 entrée)

## Phase 4 : US3 — SharePoint & Confluence

- [ ] T012 connectors/sharepoint.py (msal client credentials, Graph delta drives, download → pipeline normal, secrets Fernet) + tests 100 % mockés (découverte/delta/erreurs 401/secret jamais loggé)
- [ ] T013 [P] connectors/confluence.py (Cloud v2, pages d'espace, storage → texte structuré titres/sections, delta versions) + tests mockés
- [ ] T014 [US3] SC-006 : suites mock complètes vertes ; live différé (comptes) — note au rapport

## Phase 5 : Polish

- [ ] T015 compose : service searxng (optionnel) réactivé/documenté ; .env.example ; a11y (interrupteur web, liens externes annoncés)
- [ ] T016 /speckit-analyze + corrections + rapport-final.md + éval non régressée (SC-007)
- [ ] T017 Merge FF 005-web-agentique → main

## Dependencies & Parallel

T001→T002→(T004-T006 ∥ T003) ; T007 sur contrat ; T009/T010 indépendants dès T001 ;
T012/T013 indépendants. Agents : A = web (T002-T006, backend), B = connecteurs
(T009-T013, backend), C = UI (T007) — périmètres disjoints (C seul sur apps/web).

## Implementation Strategy

MVP = Phases 1-2. Crawler/RSS sont les seuls connecteurs vérifiables 100 % localement
— ils portent la preuve live de la vague connecteurs.
