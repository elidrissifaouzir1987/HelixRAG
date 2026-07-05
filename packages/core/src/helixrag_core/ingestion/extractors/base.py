"""Registre d'extracteurs par extension (T013).

Un extracteur transforme des octets bruts + un nom de fichier en `DocumentIR`.
La famille bureautique (pdf/docx/pptx/xlsx) passe par le service ml-inference via
`MLClient` (R10) ; les formats texte (md/txt) sont extraits en pur Python. Les
familles image/audio/vidéo (US2) délèguent à ml-inference (OCR/embedding/transcription
+ ffmpeg local) ; le code (US2/US3) est découpé en local par tree-sitter.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from helixrag_core.errors import UnsupportedFormatError
from helixrag_core.ir import DocumentIR
from helixrag_core.ml.client import MLClientProtocol
from helixrag_core.models.document import DocType


class Extractor(Protocol):
    doc_type: DocType

    async def extract(
        self, data: bytes, filename: str, *, ml: MLClientProtocol
    ) -> DocumentIR: ...


# Extensions → famille d'extracteur.
_OFFICE_EXTS = {".pdf", ".docx", ".pptx", ".xlsx"}
_TEXT_EXTS = {".md", ".markdown", ".txt"}
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
_AUDIO_EXTS = {".mp3", ".wav", ".m4a"}
_VIDEO_EXTS = {".mp4", ".mkv", ".webm"}
_CODE_EXTS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rs",
    ".c", ".h", ".cpp", ".cc", ".cxx", ".hpp", ".cs",
}

# `is_supported` sert le garde-fou 415 de l'upload : il reste borné aux formats
# validés end-to-end (US1). Les extracteurs image/audio/vidéo/code sont, eux, câblés
# dans `get_extractor` (invocables par le pipeline et les connecteurs US3) ; leur
# ouverture à l'upload direct relève de la vérification live T024/route (hors périmètre).
_SUPPORTED_EXTS = _OFFICE_EXTS | _TEXT_EXTS


def _ext(filename: str) -> str:
    return Path(filename).suffix.lower()


def is_supported(filename: str) -> bool:
    """Extension reconnue ET implémentée (US1) — sert au garde-fou 415 de l'upload."""
    return _ext(filename) in _SUPPORTED_EXTS


def doc_type_for(filename: str) -> DocType:
    """Déduit le DocType d'après l'extension (classification, indépendante de US1)."""
    ext = _ext(filename)
    if ext == ".pdf":
        return DocType.PDF
    if ext in _OFFICE_EXTS:
        return DocType.OFFICE
    if ext in _TEXT_EXTS:
        return DocType.TEXT
    if ext in _IMAGE_EXTS:
        return DocType.IMAGE
    if ext in _AUDIO_EXTS:
        return DocType.AUDIO
    if ext in _VIDEO_EXTS:
        return DocType.VIDEO
    if ext in _CODE_EXTS:
        return DocType.CODE
    raise UnsupportedFormatError(f"Extension non supportée : {ext or '(aucune)'}")


def get_extractor(filename: str) -> Extractor:
    """Retourne l'extracteur adapté au fichier ; 415 si non supporté (US1)."""
    ext = _ext(filename)
    if ext in _OFFICE_EXTS:
        from helixrag_core.ingestion.extractors.office import OfficeExtractor

        return OfficeExtractor(_office_doc_type(ext))
    if ext in _TEXT_EXTS:
        from helixrag_core.ingestion.extractors.text import TextExtractor

        return TextExtractor()
    if ext in _IMAGE_EXTS:
        from helixrag_core.ingestion.extractors.image import ImageExtractor

        return ImageExtractor()
    if ext in _AUDIO_EXTS:
        from helixrag_core.ingestion.extractors.audio import AudioExtractor

        return AudioExtractor()
    if ext in _VIDEO_EXTS:
        from helixrag_core.ingestion.extractors.video import VideoExtractor

        return VideoExtractor()
    if ext in _CODE_EXTS:
        from helixrag_core.ingestion.extractors.code import CodeExtractor

        return CodeExtractor()
    raise UnsupportedFormatError(f"Extension non supportée : {ext or '(aucune)'}")


def _office_doc_type(ext: str) -> DocType:
    return DocType.PDF if ext == ".pdf" else DocType.OFFICE
