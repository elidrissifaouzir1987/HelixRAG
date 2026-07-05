"""Schémas du contrat ml-inference (contracts/ml-inference.md) — côté client."""

from __future__ import annotations

from pydantic import BaseModel, Field


class EmbedTextRequest(BaseModel):
    texts: list[str] = Field(max_length=128)
    kind: str = "passage"  # passage | query


class EmbedTextResponse(BaseModel):
    vectors: list[list[float]]
    dim: int
    model: str


class TranscriptSegmentOut(BaseModel):
    t0: float
    t1: float
    text: str
    speaker: str | None = None


class TranscribeResponse(BaseModel):
    segments: list[TranscriptSegmentOut]
    language: str | None = None
    duration: float
    diarized: bool


class OcrBox(BaseModel):
    text: str
    bbox: list[float]


class OcrResponse(BaseModel):
    text: str
    boxes: list[OcrBox] = Field(default_factory=list)


class RerankPassage(BaseModel):
    id: str
    text: str


class RerankRequest(BaseModel):
    query: str
    passages: list[RerankPassage] = Field(max_length=64)


class RerankScore(BaseModel):
    id: str
    score: float


class RerankResponse(BaseModel):
    scores: list[RerankScore]


class MLHealth(BaseModel):
    status: str
    device: str
    models: dict[str, bool]
