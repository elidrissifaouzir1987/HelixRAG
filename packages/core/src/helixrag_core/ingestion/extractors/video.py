"""Extracteur vidéo — piste audio transcrite + keyframes OCR horodatées (T023, US2).

Deux flux fusionnés dans l'ordre temporel :
- la piste audio est extraite (`ffmpeg -vn`) puis transcrite comme un audio (mêmes
  `TranscriptSegment`) ; une vidéo muette produit un avertissement, pas un échec ;
- les images-clés sont détectées par scène (`select='gt(scene,0.3)'` + plancher
  60 s, R5) ; chaque keyframe est OCRisée → `ImageBlock(t0=timecode, ocr_text=…)`.

Les blocs sont entrelacés par temps (t0) pour que le deep-link par scène et par
passage parlé soit cohérent dans le détail du document.
"""

from __future__ import annotations

from pathlib import Path

from helixrag_core.ingestion.extractors.ffmpeg import (
    extract_keyframes,
    to_wav_16k_mono,
)
from helixrag_core.ir import (
    Block,
    DocumentIR,
    ImageBlock,
    IRMetadata,
    TranscriptSegment,
)
from helixrag_core.ml.client import MLClientProtocol
from helixrag_core.models.document import DocType

_MIME_BY_EXT = {
    ".mp4": "video/mp4",
    ".mkv": "video/x-matroska",
    ".webm": "video/webm",
}


class VideoExtractor:
    doc_type = DocType.VIDEO

    async def extract(
        self, data: bytes, filename: str, *, ml: MLClientProtocol
    ) -> DocumentIR:
        suffix = Path(filename).suffix.lower() or ".bin"
        warnings: list[str] = []
        duration: float | None = None

        # ── Piste audio → transcription (même chemin que audio.py) ──
        transcript: list[TranscriptSegment] = []
        wav = await to_wav_16k_mono(data, suffix=suffix)
        if wav is None:
            warnings.append("vidéo sans piste audio : aucune transcription.")
        else:
            result = await ml.transcribe(wav, "audio.wav", diarize=True)
            duration = result.duration
            if not result.diarized:
                warnings.append("diarisation indisponible : locuteurs non distingués.")
            for seg in result.segments:
                transcript.append(
                    TranscriptSegment(
                        text=seg.text, t0=seg.t0, t1=seg.t1, speaker=seg.speaker
                    )
                )

        # ── Keyframes par scène → OCR → ImageBlock horodatés ──
        images: list[ImageBlock] = []
        keyframes = await extract_keyframes(data, suffix)
        if not keyframes:
            warnings.append("aucune image-clé détectée dans la vidéo.")
        for timecode, png in keyframes:
            ocr = await ml.ocr(png, filename="keyframe.png")
            vector = await ml.embed_image(png, filename="keyframe.png")
            images.append(
                ImageBlock(
                    ocr_text=(ocr.text.strip() or None),
                    alt_text=None,
                    image_vector=list(vector),
                    t0=timecode,
                )
            )

        # ── Entrelacement stable par temps de début (t0) ──
        blocks: list[Block] = [*transcript, *images]
        blocks.sort(key=_start_time)

        return DocumentIR(
            metadata=IRMetadata(
                title=filename,
                mime_type=_MIME_BY_EXT.get(suffix, "video/mp4"),
                duration_seconds=duration,
            ),
            blocks=blocks,
            warnings=warnings,
        )


def _start_time(block: Block) -> float:
    t0 = getattr(block, "t0", None)
    return t0 if isinstance(t0, (int, float)) else 0.0
