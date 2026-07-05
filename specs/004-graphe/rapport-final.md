# Rapport de fin de feature — 004-graphe

**Date** : 2026-07-05 · **Branche** : `004-graphe` (mergée FF sur `main`)
**Tâches** : 15/15 · **Tests** : 236 backend + 77 frontend · ruff/mypy strict (106
fichiers)/eslint/tsc/build verts · éval RAG non régressée (rappel 100 %, 0 citation
cassée).

## Fait — démontré live (corpus réel de l'utilisateur + documents plantés)

| Critère | Preuve live |
|---|---|
| SC-001 graphe | 343 nœuds / 524 arêtes typées (personnes, projets, technologies, événements — extraction Ollama sur le corpus réel), filtres, troncature top-degré active |
| SC-002 contradictions | Deux documents plantés (lancement « 15 mars » vs « 20 juin ») → **paire détectée** avec justification correcte ; verdicts mémorisés (2e appel sans rejugement) |
| SC-003 chronologie | Entité « Omniscia » : 4 documents ordonnés, repli de date étiqueté (`ingestion`) |
| SC-004 deep search | **6,2 s** : plan de 5 étapes visibles (timeline ×3, search, related — états done/empty), bibliographie 9 passages / 6 documents, et la synthèse **relève d'elle-même les deux dates contradictoires** |
| SC-005 permissions | Tests TDD dédiés (entité partagée entre collections : seules les mentions autorisées apparaissent) |
| SC-006 extraction | Extraction Ollama typée sur tout le corpus, idempotente ; flag `force` ajouté (re-traitement après changement de modèle/correctif) |
| SC-007 / FR-012 perf | Latences mesurées : graph 41 ms (343 nœuds), timeline 4 ms, map 15 ms, related 8 ms — « temps interactif » tenu avec 2 ordres de marge |

**2 bugs réels trouvés PAR la validation live** (et corrigés, commit `b2dbfb8`) :
le plancher d'enrichissement à 200 caractères excluait les chunks courts des entités
(Omniscia/Alice Martin absents du graphe) → abaissé à 80 + flag `force` ; et un test
de couture inter-agents (dédup timeline→search) attendait un état obsolète.

## Écarts d'analyse tranchés (0 critique)

- **I1** : `contradictions` n'est PAS un outil du mode approfondi v1 (jugement LLM par
  paire + effets de bord matérialisés) — FR-008 amendé, déclenchement explicite
  uniquement.
- **U1** : contradictions **synchrones** (verdicts mémorisés, corpus labo) — contrat
  amendé. **U3** : déclenchable par tout utilisateur ayant la visibilité du document.
- **U2** : déjà couvert — FK `ON DELETE CASCADE` sur les deux chunks des verdicts.
- **A1** : latences mesurées (ci-dessus). LOW (I2/I3/I4) : specs alignées.

## Reste à faire (reporté, assumé)

- Canvas force-directed non vérifiable dans le preview headless (viewport 0) — la vue
  Liste, les filtres et le panneau sont vérifiés live ; le canvas est couvert par les
  tests (mock) et se monte sur taille de conteneur réelle. À confirmer visuellement à
  la prochaine session navigateur.
- Désambiguïsation des homonymes et fusion manuelle d'entités : hors périmètre v1.
- Arête « écrit par » : best-effort selon les métadonnées 002 (peu de docs en portent).
- Le brouillon Graphe→Chat est câblé (sessionStorage) ; à revalider visuellement.
