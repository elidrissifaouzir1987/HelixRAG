# Research — 003-retrieval-chat

## R1 — Backend de recherche sur machine sans Docker ni Postgres

- **Decision**: interface `SearchBackend` avec deux implémentations : `SqliteSearchBackend`
  (similarité cosinus calculée en Python sur les embeddings JSON de la collection
  scopée + score lexical par recouvrement de tokens normalisés ; suffisant et < 100 ms
  jusqu'à ~100 k chunks, borne documentée) et `PostgresSearchBackend` (pgvector
  `<=>` cosine + `ts_rank_cd`, top-60 chacun, RRF en SQL). Le choix est automatique
  d'après l'URL de base (`sqlite+…` → SQLite).
- **Rationale**: la machine de dev n'a pas Docker (001/R4) et installer pgvector
  Windows natif est fragile (compilation MSVC) ; la constitution IV impose de toute
  façon l'interface. Le comportement fonctionnel (fusion, seuils, citations) est
  identique et testé sur les deux ; la CI valide le backend Postgres réel (service
  container), le compose l'utilise en déploiement.
- **Alternatives considered**: Postgres natif Windows + pgvector compilé (fragile,
  hors périmètre labo), sqlite-vec (extension supplémentaire pour un gain nul à cette
  échelle), tout-Python même en prod (perd HNSW à l'échelle).

## R2 — Fusion et confiance

- **Decision**: RRF standard `score = Σ 1/(60 + rang)` sur les listes vecteur et
  lexical ; expansion graphe = chunks des documents reliés aux entités des top-10
  (1 saut, poids réduit ×0,5, ajoutés à la liste avant rerank) ; rerank cross-encoder
  top-40 → garde ≤ 10 passages au-dessus du seuil `retrieval_min_score` (défaut 0,3,
  config). Aucun passage au-dessus du seuil → chemin « sans source » (FR-002).
- **Rationale**: RRF est robuste sans calibration inter-scores ; le seuil post-rerank
  est le seul point de calibration (mesuré par l'éval).

## R3 — Providers LLM et streaming

- **Decision**: SDK officiels `anthropic` et `openai` (ce dernier sert AUSSI le
  endpoint OpenAI-compatible générique et Ollama via `/v1` — un seul code de stream),
  `google-genai` pour Gemini. Imports paresseux par provider (pas de coût si non
  configuré). Interface étendue : `stream_chat(messages, system, model, tools=None)
  -> AsyncIterator[StreamEvent]` (delta texte, usage final, erreur typée).
- **Rationale**: Ollama expose une API OpenAI-compatible : 3 chemins de code au lieu
  de 5. Les SDK gèrent les subtilités SSE de chaque fournisseur.
- **Alternatives considered**: httpx brut partout (réinvente les SDK), litellm
  (dépendance lourde, opacité).

## R4 — SSE plutôt que WebSocket

- **Decision**: `sse-starlette`, événements typés : `delta` (texte), `citations`
  (liste résolue, émise dès l'assemblage du contexte), `usage`, `suggestions`, `done`,
  `error`. POST /chat/{id}/messages retourne le flux SSE de la réponse.
- **Rationale**: unidirectionnel suffit ; passe les proxys ; EventSource natif — mais
  POST oblige fetch-stream côté client (standard, géré par le client API existant).

## R5 — Citations construites côté serveur (FR-014)

- **Decision**: le serveur numérote les passages [1..n] dans le prompt (blocs de
  données), impose au modèle de citer `[n]`, puis PARSE la réponse streamée pour ne
  résoudre que les `[n]` existants (regex sur le texte final ; `[n]` inconnu →
  affiché comme texte brut, jamais résolu). L'événement `citations` initial liste les
  passages fournis ; le rendu final marque ceux réellement cités.
- **Rationale**: le modèle ne fabrique jamais une référence résoluble ; zéro citation
  cassée par construction (SC-001).

## R6 — Coûts et catalogue

- **Decision**: catalogue statique versionné (`llm/catalog.py`) : id, provider,
  étiquettes qualité/vitesse, prix $/Mtok in/out (indicatif) ; modèles Ollama
  découverts dynamiquement (`/api/tags`, coût 0, vitesse selon taille). Coût estimé =
  usage × tarif, stocké par message.
- **Rationale**: pas d'API de tarification fiable ; l'estimation locale suffit au
  sélecteur et au suivi.

## R7 — Viewer ancré

- **Decision**: PDF via `pdfjs-dist` (rendu canvas + couche texte, surlignage par
  recherche du texte du chunk dans la page citée) ; audio/vidéo → vue transcript
  (chunks av ordonnés, scroll + focus au timecode cité) ; texte/markdown/code → vue
  texte avec ancre sur la position du chunk. Le fichier brut est servi par
  `GET /documents/{id}/versions/{no}/blob` (permissions vérifiées, Content-Type sûr,
  Content-Disposition inline).
- **Rationale**: PDF.js est la référence ; le surlignage par texte évite de stocker
  des coordonnées. Lecture AV native (waveform/player) reportée à 006.

## R8 — Éval RAG

- **Decision**: `eval/dataset.jsonl` (question, doc(s) attendu(s), mots-clés de
  réponse) sur le corpus seed ; `eval/run_eval.py` : ingère le seed si absent, pose
  chaque question via l'API retrieval (sans LLM : rappel des sources) + optionnellement
  via le chat Ollama (exactitude citations) ; sortie markdown + code retour non-zéro
  sous les seuils (SC-001). CI : job dédié sur le backend SQLite (déterministe avec
  FakeML ? Non — l'éval de rappel utilise les vrais embeddings → job local/live ; la
  CI exécute la variante FakeML structurelle : citations résolues, seuils du pipeline).
- **Rationale**: sépare rappel (dépend des vrais embeddings, mesuré localement) et
  invariants structurels (CI).
