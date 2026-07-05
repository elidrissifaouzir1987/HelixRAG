"""Registre de modèles à chargement paresseux (contrat : lazy, gardés en VRAM).

Chaque modèle est chargé au premier appel sous verrou asyncio (une seule
tentative concurrente), puis conservé. Un échec de chargement lève
ModelLoadError → 503 model_unavailable côté API ; la diarisation fait
exception (R3) : son absence est un état normal, jamais une erreur.
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Callable
from typing import Any

logger = logging.getLogger("helixrag_ml")

EMBED_MODEL_ID = os.environ.get("HELIXRAG_ML_EMBED_MODEL", "BAAI/bge-m3")
SIGLIP_MODEL_IDS = [
    os.environ.get("HELIXRAG_ML_SIGLIP_MODEL", "google/siglip2-base-patch16-224"),
    "google/siglip-base-patch16-224",  # repli si siglip2 indisponible
]
WHISPER_MODEL_ID = os.environ.get("HELIXRAG_ML_WHISPER_MODEL", "large-v3")
DIARIZATION_MODEL_ID = "pyannote/speaker-diarization-3.1"
RERANKER_MODEL_ID = os.environ.get(
    "HELIXRAG_ML_RERANKER_MODEL", "BAAI/bge-reranker-v2-m3"
)


class ModelLoadError(RuntimeError):
    """Un modèle requis n'a pas pu être chargé → 503 model_unavailable."""


def _detect_device() -> str:
    import torch

    return "cuda" if torch.cuda.is_available() else "cpu"


class LazyModel:
    """Un slot de modèle : verrou asyncio, chargement en thread, cache."""

    def __init__(self, name: str, loader: Callable[[], Any]) -> None:
        self.name = name
        self._loader = loader
        self._lock = asyncio.Lock()
        self._instance: Any = None
        self._failed: str | None = None

    @property
    def loaded(self) -> bool:
        return self._instance is not None

    async def get(self) -> Any:
        if self._instance is not None:
            return self._instance
        async with self._lock:
            if self._instance is not None:
                return self._instance
            if self._failed is not None:
                raise ModelLoadError(f"{self.name}: {self._failed}")
            try:
                logger.info("Chargement du modèle %s…", self.name)
                self._instance = await asyncio.to_thread(self._loader)
                logger.info("Modèle %s chargé.", self.name)
            except Exception as exc:
                self._failed = str(exc)
                logger.exception("Échec de chargement du modèle %s", self.name)
                raise ModelLoadError(f"{self.name}: {exc}") from exc
            return self._instance

    def reset_failure(self) -> None:
        self._failed = None


# --- Chargeurs -----------------------------------------------------------


def _load_embeddings() -> Any:
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBED_MODEL_ID, device=_detect_device())


def _load_reranker() -> Any:
    """Cross-encoder de reranking (bge-reranker-v2-m3) — GPU si disponible.

    Renvoie des scores de pertinence croisés query×passage (logits bruts).
    """
    from sentence_transformers import CrossEncoder

    return CrossEncoder(RERANKER_MODEL_ID, device=_detect_device())


def _load_siglip() -> Any:
    import torch
    from transformers import AutoModel, AutoProcessor

    device = _detect_device()
    last_error: Exception | None = None
    for model_id in SIGLIP_MODEL_IDS:
        try:
            model = AutoModel.from_pretrained(model_id, torch_dtype=torch.float32)
            processor = AutoProcessor.from_pretrained(model_id)
            model = model.to(device).eval()
            return {"model": model, "processor": processor, "model_id": model_id}
        except Exception as exc:
            last_error = exc
            logger.warning("SigLIP %s indisponible (%s), repli…", model_id, exc)
    raise RuntimeError(f"aucun modèle SigLIP chargeable: {last_error}")


def _load_whisper() -> Any:
    from faster_whisper import WhisperModel

    device = _detect_device()
    compute = "float16" if device == "cuda" else "int8"
    return WhisperModel(WHISPER_MODEL_ID, device=device, compute_type=compute)


def _load_diarization() -> Any:
    """Pipeline pyannote — uniquement si le paquet ET les poids sont disponibles.

    R3 : jamais d'erreur remontée à l'appelant ; l'appelant vérifie via
    try/except et répond diarized=false.
    """
    from pyannote.audio import Pipeline  # ImportError si extra absent

    token = (
        os.environ.get("HF_TOKEN")
        or os.environ.get("HUGGING_FACE_HUB_TOKEN")
        or None
    )
    pipeline = Pipeline.from_pretrained(DIARIZATION_MODEL_ID, use_auth_token=token)
    if pipeline is None:  # pyannote renvoie None si non autorisé
        raise RuntimeError("poids pyannote absents ou licence non acceptée")
    import torch

    if torch.cuda.is_available():
        pipeline.to(torch.device("cuda"))
    return pipeline


def _load_ocr() -> Any:
    from rapidocr import RapidOCR

    return RapidOCR()


def _load_docling() -> Any:
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    pdf_options = PdfPipelineOptions()
    pdf_options.do_ocr = True  # OCR automatique si PDF scanné (R6/R10)
    pdf_options.ocr_options = RapidOcrOptions()
    pdf_options.do_table_structure = True
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pdf_options)}
    )


class Registry:
    def __init__(self) -> None:
        self.embeddings = LazyModel("embeddings(bge-m3)", _load_embeddings)
        self.reranker = LazyModel("reranker(bge-reranker-v2-m3)", _load_reranker)
        self.image = LazyModel("image(siglip)", _load_siglip)
        self.whisper = LazyModel(f"whisper({WHISPER_MODEL_ID})", _load_whisper)
        self.diarization = LazyModel("diarization(pyannote-3.1)", _load_diarization)
        self.ocr = LazyModel("ocr(rapidocr)", _load_ocr)
        self.docling = LazyModel("docling", _load_docling)

    def health_models(self) -> dict[str, bool]:
        return {
            "embeddings": self.embeddings.loaded,
            "reranker": self.reranker.loaded,
            "image": self.image.loaded,
            "whisper": self.whisper.loaded,
            "diarization": self.diarization.loaded,
            "docling": self.docling.loaded,
        }


registry = Registry()
