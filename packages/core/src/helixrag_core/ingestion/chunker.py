"""Chunker structurel IR → passages (T012, FR-004).

Découpe le DocumentIR aux frontières de blocs (jamais au milieu d'un tableau ni
d'un bloc de code), regroupe les paragraphes d'une même section jusqu'à la cible
(R9 : tokens ≈ len/4), avec un chevauchement d'environ 15 % (reprise des derniers
paragraphes). Les segments de transcription sont regroupés par fenêtres ~60 s ;
les images deviennent des chunks dédiés. Chaque chunk porte sa langue (R7, FR/EN
ou None) et le texte embedé est préfixé du chemin de section.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import BaseModel, Field

from helixrag_core.ir import (
    Block,
    CodeBlock,
    DocumentIR,
    Heading,
    ImageBlock,
    Paragraph,
    Table,
    TranscriptSegment,
)
from helixrag_core.models.document import ChunkKind

# Fenêtre temporelle de regroupement des segments audio/vidéo (secondes).
_AV_WINDOW_SECONDS = 60.0


class ChunkDraft(BaseModel):
    """Passage prêt à indexer, avant persistance et embedding."""

    text: str
    kind: ChunkKind
    section_path: list[str] = Field(default_factory=list)
    page: int | None = None
    t0: float | None = None
    t1: float | None = None
    lang: str | None = None
    image_ref: str | None = None  # blob_key de l'image source (chunks image)
    # Vecteur SigLIP 768d de l'image source, porté par l'extracteur image/vidéo
    # jusqu'au Chunk.image_embedding. None pour tout autre chunk (rétrocompatible).
    image_vector: list[float] | None = None


def estimate_tokens(text: str) -> int:
    """Heuristique R9 : ~4 caractères par token, pas de tokenizer lourd."""
    return len(text) // 4


@lru_cache(maxsize=1)
def _detector() -> object:
    from lingua import Language, LanguageDetectorBuilder

    return LanguageDetectorBuilder.from_languages(
        Language.FRENCH, Language.ENGLISH
    ).build()


def detect_lang(text: str) -> str | None:
    """FR/EN ou None (R7) — jamais d'autre langue, jamais d'exception."""
    from lingua import Language

    detector = _detector()
    detected = detector.detect_language_of(text)  # type: ignore[attr-defined]
    if detected == Language.FRENCH:
        return "fr"
    if detected == Language.ENGLISH:
        return "en"
    return None


def _section_prefix(section_path: list[str]) -> str:
    if not section_path:
        return ""
    return " > ".join(section_path) + "\n\n"


def _embed_text(section_path: list[str], body: str) -> str:
    return _section_prefix(section_path) + body


def _make_text_chunk(
    section_path: list[str], paragraphs: list[Paragraph]
) -> ChunkDraft:
    body = "\n\n".join(p.text for p in paragraphs)
    page = next((p.page for p in paragraphs if p.page is not None), None)
    return ChunkDraft(
        text=_embed_text(section_path, body),
        kind=ChunkKind.TEXT,
        section_path=list(section_path),
        page=page,
        lang=detect_lang(body),
    )


def _flush_paragraphs(
    section_path: list[str],
    paragraphs: list[Paragraph],
    target_max: int,
    overlap_budget: int,
) -> list[ChunkDraft]:
    """Regroupe les paragraphes d'UNE section en chunks ≤ target_max tokens.

    Chaque chunk (sauf le premier) reprend les derniers paragraphes du précédent
    dans la limite du budget d'overlap (~15 %). Un paragraphe unique dépassant la
    cible n'est jamais coupé (frontière de bloc).
    """
    if not paragraphs:
        return []

    chunks: list[ChunkDraft] = []
    current: list[Paragraph] = []
    current_tokens = 0

    for para in paragraphs:
        para_tokens = estimate_tokens(para.text)
        if current and current_tokens + para_tokens > target_max:
            chunks.append(_make_text_chunk(section_path, current))
            # Overlap : reprend les derniers paragraphes dans le budget.
            carried: list[Paragraph] = []
            carried_tokens = 0
            for prev in reversed(current):
                prev_tokens = estimate_tokens(prev.text)
                if carried and carried_tokens + prev_tokens > overlap_budget:
                    break
                carried.insert(0, prev)
                carried_tokens += prev_tokens
            current = carried
            current_tokens = carried_tokens
        current.append(para)
        current_tokens += para_tokens

    if current:
        chunks.append(_make_text_chunk(section_path, current))
    return chunks


def _make_table_chunk(block: Table) -> ChunkDraft:
    body = block.to_markdown()
    return ChunkDraft(
        text=_embed_text(block.section_path, body),
        kind=ChunkKind.TABLE,
        section_path=list(block.section_path),
        page=block.page,
        lang=detect_lang(body),
    )


def _make_code_chunk(block: CodeBlock) -> ChunkDraft:
    return ChunkDraft(
        text=_embed_text(block.section_path, block.text),
        kind=ChunkKind.CODE,
        section_path=list(block.section_path),
        page=block.page,
        lang=None,  # le code n'a pas de langue naturelle
    )


def _make_image_chunk(block: ImageBlock) -> ChunkDraft | None:
    parts = [p for p in (block.ocr_text, block.caption, block.alt_text) if p]
    # Une image sans texte reconnu reste indexable si elle porte un vecteur visuel
    # (recherche image-à-image) ou une référence de blob.
    if not parts and block.image_vector is None and block.blob_key is None:
        return None
    body = "\n\n".join(parts)
    return ChunkDraft(
        text=_embed_text(block.section_path, body),
        kind=ChunkKind.IMAGE,
        section_path=list(block.section_path),
        page=block.page,
        t0=block.t0,
        t1=block.t1,
        lang=detect_lang(body) if body else None,
        image_ref=block.blob_key,
        image_vector=block.image_vector,
    )


def _make_av_chunk(segments: list[TranscriptSegment]) -> ChunkDraft:
    lines = [
        f"{seg.speaker}: {seg.text}" if seg.speaker else seg.text for seg in segments
    ]
    body = "\n".join(lines)
    return ChunkDraft(
        text=_embed_text(segments[0].section_path, body),
        kind=ChunkKind.AV,
        section_path=list(segments[0].section_path),
        page=segments[0].page,
        t0=segments[0].t0,
        t1=segments[-1].t1,
        lang=detect_lang(" ".join(seg.text for seg in segments)),
    )


def _flush_transcript(segments: list[TranscriptSegment]) -> list[ChunkDraft]:
    """Regroupe les segments en fenêtres ~60 s (frontière au dépassement)."""
    if not segments:
        return []
    chunks: list[ChunkDraft] = []
    window: list[TranscriptSegment] = []
    window_start = segments[0].t0
    for seg in segments:
        if window and seg.t1 - window_start > _AV_WINDOW_SECONDS:
            chunks.append(_make_av_chunk(window))
            window = []
            window_start = seg.t0
        window.append(seg)
    if window:
        chunks.append(_make_av_chunk(window))
    return chunks


def chunk_ir(
    ir: DocumentIR,
    *,
    target_tokens: tuple[int, int] = (300, 800),
    overlap_ratio: float = 0.15,
) -> list[ChunkDraft]:
    """Découpe un DocumentIR en passages consultables (FR-004)."""
    target_max = target_tokens[1]
    overlap_budget = int(target_max * overlap_ratio)

    chunks: list[ChunkDraft] = []
    pending_paragraphs: list[Paragraph] = []
    pending_section: list[str] = []
    pending_transcript: list[TranscriptSegment] = []

    def flush_text() -> None:
        nonlocal pending_paragraphs
        if pending_paragraphs:
            chunks.extend(
                _flush_paragraphs(
                    pending_section, pending_paragraphs, target_max, overlap_budget
                )
            )
            pending_paragraphs = []

    def flush_av() -> None:
        nonlocal pending_transcript
        if pending_transcript:
            chunks.extend(_flush_transcript(pending_transcript))
            pending_transcript = []

    for block in ir.blocks:
        block_typed: Block = block
        if isinstance(block_typed, Paragraph):
            flush_av()
            if pending_paragraphs and block_typed.section_path != pending_section:
                flush_text()
            if not pending_paragraphs:
                pending_section = list(block_typed.section_path)
            pending_paragraphs.append(block_typed)
        elif isinstance(block_typed, Table):
            flush_text()
            flush_av()
            chunks.append(_make_table_chunk(block_typed))
        elif isinstance(block_typed, CodeBlock):
            flush_text()
            flush_av()
            chunks.append(_make_code_chunk(block_typed))
        elif isinstance(block_typed, ImageBlock):
            flush_text()
            flush_av()
            image_chunk = _make_image_chunk(block_typed)
            if image_chunk is not None:
                chunks.append(image_chunk)
        elif isinstance(block_typed, TranscriptSegment):
            flush_text()
            pending_transcript.append(block_typed)
        elif isinstance(block_typed, Heading):
            # Un titre ferme la section courante ; son texte sert de contexte via
            # section_path des blocs suivants (posé par l'extracteur), pas de chunk.
            flush_text()
            flush_av()

    flush_text()
    flush_av()
    return chunks
