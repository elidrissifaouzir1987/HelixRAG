"""Service ml-inference — contrat specs/002-ingestion/contracts/ml-inference.md.

FastAPI local (port 8100, sans auth) : embeddings texte/image, transcription,
OCR, extraction de documents (docling → DocumentIR). Tous les modèles sont
chargés paresseusement (models.py) et gardés en mémoire.
"""

from __future__ import annotations

import asyncio
import io
import logging
import os
import tempfile
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from helixrag_core.ir import DocumentIR
from helixrag_ml.docling_ir import docling_to_ir
from helixrag_ml.models import ModelLoadError, registry

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("helixrag_ml")

app = FastAPI(title="helixrag-ml", version="0.1.0", docs_url=None, redoc_url=None)


# --- Enveloppe d'erreur R8 -------------------------------------------------


def _error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


class BadRequestError(Exception):
    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


@app.exception_handler(ModelLoadError)
async def _model_unavailable(_: Request, exc: ModelLoadError) -> JSONResponse:
    return _error_response(503, "model_unavailable", str(exc))


@app.exception_handler(BadRequestError)
async def _bad_request(_: Request, exc: BadRequestError) -> JSONResponse:
    return _error_response(400, "bad_request", exc.message)


@app.exception_handler(RequestValidationError)
async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
    return _error_response(422, "validation_error", str(exc.errors()[:3]))


@app.exception_handler(Exception)
async def _internal(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Erreur interne", exc_info=exc)
    return _error_response(500, "internal_error", str(exc))


# --- Schémas ---------------------------------------------------------------


class EmbedTextRequest(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=128)
    kind: Literal["passage", "query"] = "passage"


class EmbedTextResponse(BaseModel):
    vectors: list[list[float]]
    dim: int
    model: str


class RerankPassage(BaseModel):
    id: str
    text: str


class RerankRequest(BaseModel):
    query: str = Field(min_length=1)
    passages: list[RerankPassage] = Field(min_length=1, max_length=64)


class RerankScore(BaseModel):
    id: str
    score: float


class RerankResponse(BaseModel):
    scores: list[RerankScore]


class OcrBox(BaseModel):
    text: str
    bbox: list[float]


class OcrResponse(BaseModel):
    text: str
    boxes: list[OcrBox]


class TranscriptSegmentOut(BaseModel):
    t0: float
    t1: float
    text: str
    speaker: str | None = None


class TranscribeResponse(BaseModel):
    segments: list[TranscriptSegmentOut]
    language: str | None
    duration: float
    diarized: bool


# --- Helpers ---------------------------------------------------------------


async def _read_upload(file: UploadFile) -> bytes:
    data = await file.read()
    if not data:
        raise BadRequestError("fichier vide")
    return data


def _load_pil(data: bytes) -> Any:
    from PIL import Image

    try:
        image = Image.open(io.BytesIO(data))
        image.load()
        return image.convert("RGB")
    except Exception as exc:
        raise BadRequestError(f"image illisible: {exc}") from exc


def _tempfile_with_suffix(data: bytes, filename: str | None, default_suffix: str) -> Path:
    suffix = Path(filename).suffix if filename and Path(filename).suffix else default_suffix
    fd, raw_path = tempfile.mkstemp(suffix=suffix)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
    return Path(raw_path)


# --- Endpoints ---------------------------------------------------------------


@app.get("/health")
async def health() -> dict[str, Any]:
    import torch

    device = "cuda" if torch.cuda.is_available() else "cpu"
    return {"status": "ok", "device": device, "models": registry.health_models()}


@app.post("/embed/text", response_model=EmbedTextResponse)
async def embed_text(payload: EmbedTextRequest) -> EmbedTextResponse:
    model = await registry.embeddings.get()

    def _encode() -> list[list[float]]:
        vectors = model.encode(
            payload.texts,
            batch_size=32,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        return [[float(x) for x in row] for row in vectors]

    vectors = await asyncio.to_thread(_encode)
    return EmbedTextResponse(vectors=vectors, dim=len(vectors[0]), model="bge-m3")


@app.post("/rerank", response_model=RerankResponse)
async def rerank(payload: RerankRequest) -> RerankResponse:
    model = await registry.reranker.get()
    passages = payload.passages

    def _score() -> list[float]:
        pairs = [(payload.query, p.text) for p in passages]
        raw = model.predict(pairs, convert_to_numpy=True)
        return [float(x) for x in raw]

    scores = await asyncio.to_thread(_score)
    return RerankResponse(
        scores=[
            RerankScore(id=p.id, score=s)
            for p, s in zip(passages, scores, strict=True)
        ]
    )


@app.post("/embed/image")
async def embed_image(file: UploadFile = File(...)) -> dict[str, Any]:
    data = await _read_upload(file)
    image = _load_pil(data)
    bundle = await registry.image.get()

    def _encode() -> list[float]:
        import torch

        model, processor = bundle["model"], bundle["processor"]
        inputs = processor(images=image, return_tensors="pt").to(model.device)
        with torch.inference_mode():
            features = model.get_image_features(**inputs)
        # Selon la version de transformers, get_image_features renvoie un tenseur
        # ou un BaseModelOutputWithPooling — normaliser dans les deux cas.
        if not isinstance(features, torch.Tensor):
            pooled = getattr(features, "pooler_output", None)
            features = pooled if pooled is not None else features.last_hidden_state.mean(dim=1)
        features = torch.nn.functional.normalize(features, p=2, dim=-1)
        return [float(x) for x in features[0].cpu().tolist()]

    vector = await asyncio.to_thread(_encode)
    model_name = "siglip2" if "siglip2" in bundle["model_id"] else "siglip"
    return {"vector": vector, "dim": len(vector), "model": model_name}


@app.post("/ocr", response_model=OcrResponse)
async def ocr(file: UploadFile = File(...)) -> OcrResponse:
    data = await _read_upload(file)
    image = _load_pil(data)
    engine = await registry.ocr.get()

    def _run() -> OcrResponse:
        import numpy as np

        output = engine(np.array(image))  # rapidocr v3 : RapidOCROutput
        boxes: list[OcrBox] = []
        points_list = getattr(output, "boxes", None)
        texts = getattr(output, "txts", None)
        if points_list is not None and texts is not None:
            for points, text in zip(points_list, texts, strict=False):
                xs = [float(p[0]) for p in points]
                ys = [float(p[1]) for p in points]
                boxes.append(OcrBox(text=str(text), bbox=[min(xs), min(ys), max(xs), max(ys)]))
        return OcrResponse(text="\n".join(b.text for b in boxes), boxes=boxes)

    return await asyncio.to_thread(_run)


@app.post("/transcribe", response_model=TranscribeResponse)
async def transcribe(
    file: UploadFile = File(...),
    diarize: bool = Form(False),
    language: Literal["fr", "en"] | None = Form(None),
) -> TranscribeResponse:
    data = await _read_upload(file)
    whisper = await registry.whisper.get()
    path = _tempfile_with_suffix(data, file.filename, ".wav")
    try:
        def _transcribe() -> tuple[list[TranscriptSegmentOut], str | None, float]:
            segments_iter, info = whisper.transcribe(
                str(path), language=language, vad_filter=True
            )
            segments = [
                TranscriptSegmentOut(t0=float(s.start), t1=float(s.end), text=s.text.strip())
                for s in segments_iter
            ]
            return segments, info.language, float(info.duration)

        segments, detected_language, duration = await asyncio.to_thread(_transcribe)

        diarized = False
        if diarize and segments:
            try:
                pipeline = await registry.diarization.get()

                def _diarize() -> list[tuple[float, float, str]]:
                    annotation = pipeline(str(path))
                    return [
                        (float(turn.start), float(turn.end), str(label))
                        for turn, _, label in annotation.itertracks(yield_label=True)
                    ]

                turns = await asyncio.to_thread(_diarize)
                for segment in segments:
                    best, best_overlap = None, 0.0
                    for t0, t1, label in turns:
                        overlap = min(segment.t1, t1) - max(segment.t0, t0)
                        if overlap > best_overlap:
                            best, best_overlap = label, overlap
                    segment.speaker = best
                diarized = True
            except ModelLoadError as exc:
                # R3 : poids pyannote absents → transcription sans locuteurs, jamais d'erreur.
                logger.warning("Diarisation indisponible: %s", exc)
                registry.diarization.reset_failure()

        return TranscribeResponse(
            segments=segments,
            language=detected_language,
            duration=duration,
            diarized=diarized,
        )
    finally:
        path.unlink(missing_ok=True)


@app.post("/extract/document", response_model=DocumentIR)
async def extract_document(file: UploadFile = File(...)) -> DocumentIR:
    data = await _read_upload(file)
    converter = await registry.docling.get()
    path = _tempfile_with_suffix(data, file.filename, ".pdf")
    try:
        def _convert() -> DocumentIR:
            result = converter.convert(str(path))
            return docling_to_ir(result.document, mime_type=file.content_type)

        return await asyncio.to_thread(_convert)
    except ModelLoadError:
        raise
    except Exception as exc:
        raise BadRequestError(f"extraction impossible ({Path(file.filename or '?').name}): {exc}")
    finally:
        path.unlink(missing_ok=True)
