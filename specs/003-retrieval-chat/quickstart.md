# Quickstart — 003-retrieval-chat

## Prérequis

- 002 opérationnel (API 8000, ml-inference 8100 avec modèles en cache).
- **Ollama** avec au moins un modèle chat (ex. `ollama pull qwen2.5:7b`) — parcours
  sans clé API. Clés cloud optionnelles (réglages admin).

## Démarrage

Identique à 002 (3 terminaux). Nouveau : page **Réglages → Fournisseurs** (admin)
pour les clés cloud ; le sélecteur de modèle du Chat liste Ollama automatiquement.

## Vérification automatisée

```powershell
.\scripts\verify.ps1          # + tests retrieval/chat/citations (SQLite, FakeLLM)
uv run python eval/run_eval.py --structural   # invariants citations (CI)
uv run python eval/run_eval.py                # rappel sources RÉEL (embeddings live)
```

## Scénarios de validation live (SC)

1. **SC-004 hors-ligne** : services relancés `HF_HUB_OFFLINE=1`, aucune clé cloud →
   question sur le corpus démo → réponse citée streamée (Ollama) → clic citation →
   passage surligné. 0 connexion sortante.
2. **SC-001/SC-002** : `eval/run_eval.py` → rappel ≥ 80 %, citations résolues 100 %,
   ≥ 5 questions hors corpus → mention explicite d'absence de source.
3. **SC-003** : chrono recherche < 2 s, premier token < 5 s (local).
4. **SC-005** : member scopé → jamais un passage hors collections (tests + spot live).
5. **SC-006** : changer de modèle en cours de conversation (Ollama → cloud si clé).
6. **SC-007** : citation PDF → page + surlignage ; citation audio → transcript au
   timecode ±2 s.
7. **SC-008** : couper Ollama en plein stream → message « interrompue » relançable.
8. **Duel** : question sur 2 modèles côte à côte, poursuite avec l'un des deux.
