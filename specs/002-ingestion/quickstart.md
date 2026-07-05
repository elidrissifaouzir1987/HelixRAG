# Quickstart — 002-ingestion

## Prérequis machine (une fois)

```powershell
winget install ffmpeg                     # extraction audio/vidéo (vérifier: ffmpeg -version)
cd apps\ml-inference ; uv sync            # projet uv séparé (torch cu128, ~5 Go)
# Diarisation (optionnel, recommandé) : accepter les licences pyannote sur HF puis
#   uv run huggingface-cli login          # token = téléchargement unique des poids
```

## Démarrage natif

```powershell
# Terminal 1 — service ML (GPU). Après le premier téléchargement des modèles,
# HF_HUB_OFFLINE=1 garantit ZÉRO requête sortante (SC-002, vérifié : 0 connexion).
cd apps\ml-inference
$env:HF_HUB_OFFLINE=1 ; $env:TRANSFORMERS_OFFLINE=1
uv run uvicorn helixrag_ml.main:app --port 8100
# Terminal 2 — API (la LocalJobQueue exécute l'ingestion dans ce process)
uv run --package helixrag-api uvicorn helixrag_api.asgi:app --reload --port 8000
# Terminal 3 — web
cd apps\web ; npm run dev
```

Mode compose : `docker compose up` démarre en plus `workers` (ARQ) + `redis` ;
`HELIXRAG_REDIS_URL` bascule automatiquement la JobQueue sur ARQ.

## Vérification automatisée

```powershell
.\scripts\verify.ps1          # inclut les nouveaux tests (pipeline, chunker, dédup, permissions)
```

## Scénarios de validation live (SC)

1. **SC-001/SC-002** : couper le réseau → uploader le lot `seed/demo-mixte/` (20
   fichiers, 10 familles) dans une collection → file 100 % `done` → chaque document
   consultable avec passages ancrés.
2. **SC-003** : uploader `fixtures/scanned.pdf` → texte OCR visible dans les chunks.
3. **SC-004** : uploader un audio 2 voix → transcription horodatée + locuteurs.
4. **SC-005** : uploader `rapport.pdf` puis le faire arriver via dossier surveillé →
   1 document, 2 localisations.
5. **SC-006** : source Git sur un dépôt local de 200 fichiers → commit modifiant 2
   fichiers → run suivant : `stats.ingested == 2`, version précédente consultable.
6. **SC-007** : user member hors collection → Bibliothèque et file vides (aussi couvert
   par tests automatisés).
7. **SC-008** : lot avec 1 fichier corrompu → 9 done + 1 failed avec cause → retry.
8. **SC-009** : tuer l'API pendant un lot → relancer → les jobs repartent, aucun
   document à moitié servi.
