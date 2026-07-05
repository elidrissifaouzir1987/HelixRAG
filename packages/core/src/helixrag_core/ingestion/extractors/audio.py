"""Extracteur audio — normalisation ffmpeg → transcription diarisée (T022, US2).

ffmpeg convertit le média en WAV 16 kHz mono (contrat whisper), puis `ml.transcribe`
(diarize=True) produit des `TranscriptSegment` horodatés avec locuteurs. La durée est
portée dans `metadata.duration_seconds`. Un audio sans parole détectée n'est PAS une
erreur : le document est ingéré avec un avertissement (edge case du spec).
"""

from __future__ import annotations

from pathlib import Path

from helixrag_core.ingestion.extractors.ffmpeg import to_wav_16k_mono
from helixrag_core.ir import DocumentIR, IRMetadata, TranscriptSegment
from helixrag_core.ml.client import MLClientProtocol
from helixrag_core.models.document import DocType

_MIME_BY_EXT = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
}


class AudioExtractor:
    doc_type = DocType.AUDIO

    async def extract(
        self, data: bytes, filename: str, *, ml: MLClientProtocol
    ) -> DocumentIR:
        suffix = Path(filename).suffix.lower() or ".bin"
        wav = await to_wav_16k_mono(data, suffix=suffix)
        warnings: list[str] = []
        segments: list[TranscriptSegment] = []
        duration: float | None = None

        if wav is None:
            # Média sans piste audio exploitable : rien à transcrire.
            warnings.append("aucune parole détectée : média sans piste audio.")
        else:
            result = await ml.transcribe(wav, "audio.wav", diarize=True)
            duration = result.duration
            if not result.diarized:
                warnings.append("diarisation indisponible : locuteurs non distingués.")
            for seg in result.segments:
                segments.append(
                    TranscriptSegment(
                        text=seg.text,
                        t0=seg.t0,
                        t1=seg.t1,
                        speaker=seg.speaker,
                    )
                )
            if not segments:
                warnings.append("aucune parole détectée dans l'audio.")

        return DocumentIR(
            metadata=IRMetadata(
                title=filename,
                mime_type=_MIME_BY_EXT.get(suffix, "audio/mpeg"),
                duration_seconds=duration,
            ),
            blocks=list(segments),
            warnings=warnings,
        )
