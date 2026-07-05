"""Document IR — la représentation intermédiaire unique (constitution V).

Tout extracteur produit un DocumentIR ; tout l'aval (chunking, enrichissement,
indexation) ne connaît que lui. C'est aussi le format d'échange avec ml-inference
(`POST /extract/document`, research R10).
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field


class IRMetadata(BaseModel):
    title: str | None = None
    author: str | None = None
    created: str | None = None  # ISO 8601 si connu
    modified: str | None = None
    language: str | None = None  # dominante, si connue
    mime_type: str | None = None
    page_count: int | None = None
    duration_seconds: float | None = None  # audio/vidéo
    extra: dict[str, str | int | float | bool | None] = Field(default_factory=dict)


class _BlockBase(BaseModel):
    page: int | None = None
    section_path: list[str] = Field(default_factory=list)


class Heading(_BlockBase):
    kind: Literal["heading"] = "heading"
    level: int = Field(ge=1, le=6)
    text: str


class Paragraph(_BlockBase):
    kind: Literal["paragraph"] = "paragraph"
    text: str


class Table(_BlockBase):
    kind: Literal["table"] = "table"
    rows: list[list[str]]
    caption: str | None = None

    def to_markdown(self) -> str:
        if not self.rows:
            return ""
        header, *body = self.rows
        lines = [
            "| " + " | ".join(header) + " |",
            "| " + " | ".join("---" for _ in header) + " |",
        ]
        lines.extend("| " + " | ".join(row) + " |" for row in body)
        if self.caption:
            lines.insert(0, f"**{self.caption}**\n")
        return "\n".join(lines)


class CodeBlock(_BlockBase):
    kind: Literal["code"] = "code"
    text: str
    language: str | None = None
    symbol: str | None = None  # fonction/classe (extracteur code)
    path: str | None = None  # chemin du fichier dans le dépôt


class ImageBlock(_BlockBase):
    kind: Literal["image"] = "image"
    ocr_text: str | None = None
    caption: str | None = None  # enrichissement optionnel
    alt_text: str | None = None
    blob_key: str | None = None  # image extraite stockée dans le BlobStore
    # Embedding SigLIP 768d de l'image (extracteur image/vidéo) → Chunk.image_embedding.
    image_vector: list[float] | None = None
    t0: float | None = None  # keyframe vidéo : timecode
    t1: float | None = None


class TranscriptSegment(_BlockBase):
    kind: Literal["transcript"] = "transcript"
    text: str
    t0: float
    t1: float
    speaker: str | None = None


class PageBreak(_BlockBase):
    kind: Literal["page_break"] = "page_break"


Block = Annotated[
    Heading | Paragraph | Table | CodeBlock | ImageBlock | TranscriptSegment | PageBreak,
    Field(discriminator="kind"),
]


class DocumentIR(BaseModel):
    metadata: IRMetadata = Field(default_factory=IRMetadata)
    blocks: list[Block] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)  # ex. « diarisation indisponible »
