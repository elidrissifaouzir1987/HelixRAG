"""MLClient — unique consommateur du service ml-inference (research R4/R10).

FakeMLClient reproduit le contrat de façon déterministe pour les tests :
vecteurs seedés par SHA du texte, transcriptions et extractions rejouées.
"""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Protocol

import httpx

from helixrag_core.ir import DocumentIR
from helixrag_core.ml.schemas import (
    EmbedTextRequest,
    EmbedTextResponse,
    MLHealth,
    OcrResponse,
    TranscribeResponse,
    TranscriptSegmentOut,
)
from helixrag_core.models.document import EMBEDDING_DIM, IMAGE_EMBEDDING_DIM

_TIMEOUT = httpx.Timeout(600.0, connect=10.0)  # transcription/extraction longues


class MLClientError(RuntimeError):
    """Service ML injoignable ou en erreur — le job repassera plus tard (R1)."""


class MLClientProtocol(Protocol):
    async def health(self) -> MLHealth: ...

    async def embed_texts(self, texts: list[str], kind: str = "passage") -> list[list[float]]: ...

    async def embed_image(self, image: bytes, filename: str = "image.png") -> list[float]: ...

    async def transcribe(
        self, audio: bytes, filename: str, *, diarize: bool = True
    ) -> TranscribeResponse: ...

    async def ocr(self, image: bytes, filename: str = "image.png") -> OcrResponse: ...

    async def extract_document(self, data: bytes, filename: str) -> DocumentIR: ...


class MLClient:
    def __init__(self, base_url: str) -> None:
        self._client = httpx.AsyncClient(base_url=base_url, timeout=_TIMEOUT)

    async def _post(self, url: str, **kwargs: object) -> httpx.Response:
        try:
            response = await self._client.post(url, **kwargs)  # type: ignore[arg-type]
            response.raise_for_status()
            return response
        except httpx.HTTPError as exc:
            raise MLClientError(f"ml-inference {url}: {exc}") from exc

    async def health(self) -> MLHealth:
        try:
            response = await self._client.get("/health")
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise MLClientError(f"ml-inference /health: {exc}") from exc
        return MLHealth.model_validate(response.json())

    async def embed_texts(self, texts: list[str], kind: str = "passage") -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), 128):  # contrat : ≤128 textes par appel
            batch = texts[start : start + 128]
            payload = EmbedTextRequest(texts=batch, kind=kind)
            response = await self._post("/embed/text", json=payload.model_dump())
            vectors.extend(EmbedTextResponse.model_validate(response.json()).vectors)
        return vectors

    async def embed_image(self, image: bytes, filename: str = "image.png") -> list[float]:
        response = await self._post("/embed/image", files={"file": (filename, image)})
        return [float(x) for x in response.json()["vector"]]

    async def transcribe(
        self, audio: bytes, filename: str, *, diarize: bool = True
    ) -> TranscribeResponse:
        response = await self._post(
            "/transcribe",
            files={"file": (filename, audio)},
            data={"diarize": str(diarize).lower()},
        )
        return TranscribeResponse.model_validate(response.json())

    async def ocr(self, image: bytes, filename: str = "image.png") -> OcrResponse:
        response = await self._post("/ocr", files={"file": (filename, image)})
        return OcrResponse.model_validate(response.json())

    async def extract_document(self, data: bytes, filename: str) -> DocumentIR:
        response = await self._post("/extract/document", files={"file": (filename, data)})
        return DocumentIR.model_validate(response.json())

    async def aclose(self) -> None:
        await self._client.aclose()


def deterministic_vector(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """Vecteur unitaire déterministe seedé par le SHA du texte (tests)."""
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    values = [(digest[i % 32] - 127.5) / 127.5 + 0.001 * (i // 32) for i in range(dim)]
    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    return [v / norm for v in values]


class FakeMLClient:
    """Contrat ml-inference sans réseau — déterministe (tests)."""

    def __init__(self, ir_fixtures_dir: Path | None = None) -> None:
        self.ir_fixtures_dir = ir_fixtures_dir
        self.embedded_texts: list[str] = []

    async def health(self) -> MLHealth:
        return MLHealth(
            status="ok",
            device="fake",
            models={"embeddings": True, "image": True, "whisper": True, "diarization": True},
        )

    async def embed_texts(self, texts: list[str], kind: str = "passage") -> list[list[float]]:
        self.embedded_texts.extend(texts)
        return [deterministic_vector(t) for t in texts]

    async def embed_image(self, image: bytes, filename: str = "image.png") -> list[float]:
        # SigLIP vit dans un espace 768d distinct du texte (IMAGE_EMBEDDING_DIM).
        return deterministic_vector(
            hashlib.sha256(image).hexdigest(), dim=IMAGE_EMBEDDING_DIM
        )

    async def transcribe(
        self, audio: bytes, filename: str, *, diarize: bool = True
    ) -> TranscribeResponse:
        return TranscribeResponse(
            segments=[
                TranscriptSegmentOut(
                    t0=0.0, t1=4.2, text="Bonjour, bienvenue à la réunion.", speaker="SPEAKER_00"
                ),
                TranscriptSegmentOut(
                    t0=4.4, t1=9.8, text="Merci, commençons par le budget.", speaker="SPEAKER_01"
                ),
            ],
            language="fr",
            duration=10.0,
            diarized=diarize,
        )

    async def ocr(self, image: bytes, filename: str = "image.png") -> OcrResponse:
        # Texte OCR déterministe et distinct par image (les keyframes vidéo diffèrent).
        short = hashlib.sha256(image).hexdigest()[:8]
        return OcrResponse(text=f"TEXTE OCR SIMULÉ {short}", boxes=[])

    async def extract_document(self, data: bytes, filename: str) -> DocumentIR:
        if self.ir_fixtures_dir is not None:
            candidate = self.ir_fixtures_dir / (Path(filename).name + ".ir.json")
            if candidate.exists():
                return DocumentIR.model_validate_json(candidate.read_text(encoding="utf-8"))
        raise MLClientError(f"aucune fixture IR pour {filename}")

    async def aclose(self) -> None:
        return None
