# Contrat interne — service ml-inference (HTTP, port 8100)

Service local sans auth (bind 127.0.0.1 en natif ; réseau compose interne sinon).
Modèles chargés paresseusement au premier appel, gardés en VRAM.

| Méthode | Route | Corps | Réponse |
|---|---|---|---|
| GET | `/health` | — | `{status, device: "cuda"\|"cpu", models: {embeddings: bool, image: bool, whisper: bool, diarization: bool}}` |
| POST | `/embed/text` | `{texts: string[] (≤128), kind: "passage"\|"query"}` | `{vectors: float[][], dim: 1024, model: "bge-m3"}` |
| POST | `/embed/image` | multipart image | `{vector: float[], dim, model: "siglip2"}` |
| POST | `/transcribe` | multipart audio WAV/MP3 + `{diarize: bool, language?: "fr"\|"en"}` | `{segments: [{t0, t1, text, speaker?}], language, duration, diarized: bool}` |
| POST | `/ocr` | multipart image | `{text, boxes: [{text, bbox}]}` |
| POST | `/extract/document` | multipart fichier (pdf/docx/pptx/xlsx) | **DocumentIR** JSON (`helixrag_core.ir`) — docling : structure, tableaux, OCR fallback (R10) |

Erreurs : enveloppe d'erreur des conventions 001 (`{"error":{code,message}}`). `503 model_unavailable` si un modèle requis ne peut pas se
charger (ex. poids pyannote absents → `transcribe` répond `diarized: false` plutôt que
503, cf. research R3).

`MLClient` (packages/core/ml/client.py) est le seul consommateur ; `FakeMLClient`
reproduit ce contrat avec des vecteurs déterministes (seed = SHA du texte) et des
transcriptions fixes pour les tests.
