# Rapport de fin de feature — 003-retrieval-chat

**Date** : 2026-07-05 · **Branche** : `003-retrieval-chat` (mergée FF sur `main`)
**Tâches** : 28/28 · **Tests** : 187 backend + 63 frontend · ruff + mypy strict (97
fichiers) + eslint + tsc + build verts · éval RAG structurelle : rappel 100 %,
« aucune source » 5/5, **0 citation cassée** · suite complète ≈ 2 min.

## Fait — et démontré en conditions réelles (RTX 5090, Ollama, zéro clé API)

| Critère | Preuve live |
|---|---|
| SC-001/002 éval | 20 QA : rappel 100 % ; 5/5 questions hors corpus → texte fixe « aucune source » (pas d'appel LLM → hallucination sourcée impossible) |
| SC-003 latence | Premier token **0,56 s** à chaud (qwen2.5:7b), réponse complète 1,78 s |
| SC-004 local | Parcours complet question → réponse citée `[1][2]` correcte → sources résolues, sans aucune clé API |
| SC-006 modèle | Duel → choose : `model_id` de la conversation bascule sur la branche retenue ; modèle+coût affichés par message (UI vérifiée) |
| SC-007 viewer | Citation PDF → viewer pages 1-2 rendues (pdfjs) + extrait cité ; citation audio → TranscriptViewer, 5 segments horodatés, focus au timecode |
| Duel | qwen2.5:7b vs qwen2.5:32b en parallèle réel : 2 branches entrelacées par message_id, réponses toutes deux correctes et citées, un seul done, choose 204 → branche perdante masquée |
| Titres/suggestions | Titres auto générés en live (« Moteur Recherche Hybride Omniscia », « Heure de la réunion ») ; suggestions de suivi cliquables |
| /rerank GPU | 0,995 vs 1,6e-05 (pertinent vs bruit), ~50 ms/32 passages, +2,3 Go VRAM |

Architecture livrée : `SearchBackend` (SQLite dev natif ↔ Postgres pgvector en CI/
compose), fusion RRF + expansion graphe + rerank cross-encoder + seuil de confiance,
citations **construites côté serveur** (`[n]` inconnu = texte brut), routeur LLM 5
fournisseurs (SDK paresseux, clés Fernet write-only), SSE complet (interruption propre,
verrou 409), conversations scopées avec titres auto/régénération/suggestions, viewer
ancré (PDF/transcript/texte), duel, traces admin, historique borné
(`chat_history_max_chars`), éval RAG de non-régression.

Deux bugs réels trouvés et corrigés PAR le test live : rate-limit `/auth/refresh`
partagé avec le login (429 en usage légitime → limiteur dédié 60/min) ; tri des modèles
Ollama (70B présélectionné → tri par taille croissante).

## Reste à faire (reporté, assumé)

- **Chronos live avec surlignage PDF précis** : le rendu dev met ~30 s au premier
  chargement (transformation Vite du worker pdfjs) — en production le worker est un
  asset statique ; à re-vérifier sur build (006).
- **Signalement UI de la troncature d'historique** : la troncature est implémentée et
  testée ; l'indication dans le détail du message est cosmétique (006).
- **SC-008 live** (coupure du provider en plein stream) : couvert par tests unitaires ;
  la coupure volontaire live reste à faire à l'occasion.
- **Réécriture de requête** : infrastructure en place (`rewritten_queries` dans les
  traces), passe de reformulation activable en 005 (recherche approfondie).
- Clé cloud réelle non testée (aucune clé fournie) — le chemin « cloud » est démontré
  par le provider OpenAI-compatible pointé sur Ollama et par les tests mockés.
- Job CI Postgres : vert en CI seulement (pas de Postgres local) — validation compose à
  l'occasion d'un déploiement.
