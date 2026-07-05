"""Registre d'extracteurs par extension (T013).

Un extracteur transforme des octets bruts + un nom de fichier en `DocumentIR`.
La famille bureautique (pdf/docx/pptx/xlsx) passe par le service ml-inference via
`MLClient` (R10) ; les formats texte (md/txt) sont extraits en pur Python.
Les familles image/audio/vidéo/code sont réservées (US2/US3).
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


# Extensions → famille d'extracteur. Les familles image/audio/vidéo/code sont
# déclarées pour que `doc_type_for` les classe, mais leurs extracteurs arrivent
# en US2/US3 (get_extractor lève UnsupportedFormatError d'ici là).
_OFFICE_EXTS = {".pdf", ".docx", ".pptx", ".xlsx"}
_TEXT_EXTS = {".md", ".markdown", ".txt"}
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
_AUDIO_EXTS = {".mp3", ".wav", ".m4a"}
_VIDEO_EXTS = {".mp4", ".mkv", ".webm"}
_CODE_EXTS = {".py", ".js", ".ts", ".java", ".go", ".rs", ".c", ".cpp", ".rb"}

_SUPPORTED_EXTS = _OFFICE_EXTS | _TEXT_EXTS  # implémentés en US1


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
    raise UnsupportedFormatError(f"Extension non supportée : {ext or '(aucune)'}")


def _office_doc_type(ext: str) -> DocType:
    return DocType.PDF if ext == ".pdf" else DocType.OFFICE
