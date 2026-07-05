"""Extracteur image — OCR + EXIF + embedding visuel SigLIP (T021, US2).

PIL ouvre l'image (dimensions, mode, EXIF : dates, appareil, GPS) ; `ml.ocr`
reconnaît le texte ; `ml.embed_image` produit le vecteur SigLIP 768d transporté
jusqu'au `Chunk.image_embedding`. L'IR produit un unique `ImageBlock` (ocr_text
rempli, alt_text=None) plus des métadonnées (mime, dimensions dans `extra`). La
description « vision » de l'image est un enrichissement de la feature 004 — pas ici.
"""

from __future__ import annotations

import io
from typing import Any

from PIL import ExifTags, Image, UnidentifiedImageError

from helixrag_core.errors import AppError
from helixrag_core.ir import DocumentIR, ImageBlock, IRMetadata
from helixrag_core.ml.client import MLClientProtocol
from helixrag_core.models.document import DocType

# Types EXIF utiles (nom lisible → tag brut) résolus une fois.
_TAG_BY_NAME = {name: tag for tag, name in ExifTags.TAGS.items()}
_GPS_TAG = next((t for t, n in ExifTags.TAGS.items() if n == "GPSInfo"), None)

_MIME_BY_FORMAT = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "WEBP": "image/webp",
    "MPO": "image/jpeg",
}


class ImageExtractor:
    doc_type = DocType.IMAGE

    async def extract(
        self, data: bytes, filename: str, *, ml: MLClientProtocol
    ) -> DocumentIR:
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.load()
                width, height = img.size
                fmt = (img.format or "").upper()
                exif = _read_exif(img)
        except (UnidentifiedImageError, OSError) as exc:
            raise AppError(f"Image illisible ({filename}) : {exc}") from exc

        mime = _MIME_BY_FORMAT.get(fmt, "application/octet-stream")

        # OCR + embedding visuel via le service ml-inference (FakeML en test).
        ocr = await ml.ocr(data, filename=filename)
        vector = await ml.embed_image(data, filename=filename)

        extra: dict[str, str | int | float | bool | None] = {
            "width": width,
            "height": height,
        }
        extra.update(exif.get("extra", {}))

        block = ImageBlock(
            ocr_text=(ocr.text.strip() or None),
            alt_text=None,
            image_vector=list(vector),
        )
        return DocumentIR(
            metadata=IRMetadata(
                title=filename,
                mime_type=mime,
                created=exif.get("created"),
                extra=extra,
            ),
            blocks=[block],
        )


def _read_exif(img: Image.Image) -> dict[str, Any]:
    """Extrait dates, appareil et GPS (si présents) de l'EXIF — best-effort."""
    result: dict[str, Any] = {}
    extra: dict[str, str | int | float | bool | None] = {}
    try:
        exif = img.getexif()
    except Exception:
        return {"extra": extra}
    if not exif:
        return {"extra": extra}

    def _tag(name: str) -> Any:
        tag = _TAG_BY_NAME.get(name)
        return exif.get(tag) if tag is not None else None

    make = _tag("Make")
    model = _tag("Model")
    if make or model:
        extra["camera"] = " ".join(str(x).strip() for x in (make, model) if x).strip()

    # DateTimeOriginal (via IFD Exif) ou DateTime (racine) → ISO 8601 approx.
    dt_raw = _tag("DateTime")
    try:
        exif_ifd = exif.get_ifd(ExifTags.IFD.Exif)
        dt_raw = exif_ifd.get(_TAG_BY_NAME.get("DateTimeOriginal", -1), dt_raw)
    except Exception:
        pass
    created = _exif_datetime_to_iso(dt_raw)
    if created:
        result["created"] = created

    gps = _read_gps(exif)
    if gps is not None:
        extra["gps_latitude"] = gps[0]
        extra["gps_longitude"] = gps[1]

    result["extra"] = extra
    return result


def _exif_datetime_to_iso(value: Any) -> str | None:
    """EXIF « YYYY:MM:DD HH:MM:SS » → « YYYY-MM-DDTHH:MM:SS » (ISO 8601)."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    if len(value) < 19 or ":" not in value:
        return None
    date_part, _, time_part = value.partition(" ")
    iso_date = date_part.replace(":", "-", 2)
    return f"{iso_date}T{time_part}" if time_part else iso_date


def _read_gps(exif: Image.Exif) -> tuple[float, float] | None:
    if _GPS_TAG is None:
        return None
    try:
        gps = exif.get_ifd(_GPS_TAG)
    except Exception:
        return None
    if not gps:
        return None
    lat = _gps_to_degrees(gps.get(2), gps.get(1))
    lon = _gps_to_degrees(gps.get(4), gps.get(3))
    if lat is None or lon is None:
        return None
    return lat, lon


def _gps_to_degrees(dms: Any, ref: Any) -> float | None:
    """(deg, min, sec) + réf N/S/E/W → degrés décimaux signés."""
    try:
        deg, minutes, seconds = (float(x) for x in dms)
    except (TypeError, ValueError):
        return None
    value = deg + minutes / 60.0 + seconds / 3600.0
    if isinstance(ref, (bytes, str)) and str(ref).strip().upper() in {"S", "W"}:
        value = -value
    return round(value, 6)
