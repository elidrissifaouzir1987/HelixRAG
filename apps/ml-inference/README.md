# helixrag-ml — service ml-inference (GPU)

Service HTTP local (port 8100, sans auth, bind 127.0.0.1) qui centralise tout le
lourd ML du monorepo : embeddings BGE-M3 (1024d), embeddings image SigLIP (768d),
transcription faster-whisper large-v3, OCR RapidOCR, extraction de documents
docling → `DocumentIR`. Contrat : `specs/002-ingestion/contracts/ml-inference.md`.

**Projet uv indépendant** (research R4) : il n'est PAS membre du workspace racine.
Son lock embarque torch cu128 (index PyTorch) ; le reste du monorepo ne dépend
jamais de torch.

## Installation

```bash
cd apps/ml-inference
uv sync                      # télécharge torch cu128 (~3,3 Go) + dépendances
```

Les modèles sont téléchargés depuis Hugging Face **au premier appel** de chaque
endpoint puis servis depuis le cache local (`~/.cache/huggingface`) :

| Modèle | Endpoint | Taille disque |
|---|---|---|
| BAAI/bge-m3 | /embed/text | ~2,3 Go |
| google/siglip2-base-patch16-224 (repli siglip) | /embed/image | ~0,9 Go |
| Systran/faster-whisper-large-v3 | /transcribe | ~3 Go |
| docling (layout + TableFormer + RapidOCR) | /extract/document, /ocr | ~0,5 Go |
| pyannote/speaker-diarization-3.1 (optionnel) | /transcribe diarize | ~30 Mo |

### Diarisation (optionnelle, R3)

Le modèle pyannote est **gated** (licence gratuite à accepter sur Hugging Face).
Sans lui, `/transcribe` répond normalement avec `diarized: false` — jamais d'erreur.
Pour l'activer :

```bash
uv sync --extra diarization
# accepter la licence de pyannote/speaker-diarization-3.1 sur huggingface.co
set HF_TOKEN=hf_...          # nécessaire UNE FOIS pour le téléchargement
```

Après le premier téléchargement, l'inférence fonctionne hors-ligne (SC-002).

## Démarrage

```bash
uv run uvicorn helixrag_ml.main:app --host 127.0.0.1 --port 8100
```

`GET /health` doit répondre `{"status": "ok", "device": "cuda", ...}`.

## VRAM attendue (RTX 5090, mesuré)

Chargement paresseux : chaque modèle n'occupe la VRAM qu'après son premier appel.

| État | VRAM ≈ |
|---|---|
| service démarré, aucun modèle | ~0 Mo |
| + BGE-M3 (fp32) | ~2,5 Go |
| + SigLIP base | ~0,5 Go |
| + whisper large-v3 (fp16) | ~3,2 Go |
| tout chargé | ~6,5 Go |

L'OCR RapidOCR et docling tournent principalement sur CPU (onnxruntime CPU).

## Mode hors-ligne strict (SC-002)

Une fois les modèles en cache (premier démarrage), lancez le service avec
`HF_HUB_OFFLINE=1` et `TRANSFORMERS_OFFLINE=1` : huggingface_hub cesse ses
vérifications d'etag en ligne et l'ingestion ne produit **aucune** connexion
sortante (démontré : 0 connexion non-loopback pendant un lot de 20 fichiers).
