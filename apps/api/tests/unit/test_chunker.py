"""Tests TDD du chunker structurel (T011, FR-004).

Règles vérifiées : frontières de blocs/sections, cible 300-800 tokens (R9 :
len/4), chevauchement 15 %, tableau et code jamais coupés, section_path
préfixé au texte, page conservée, fenêtres AV ~60 s, langue par chunk (R7).
"""

from helixrag_core.ingestion.chunker import ChunkDraft, chunk_ir, estimate_tokens
from helixrag_core.ir import (
    CodeBlock,
    DocumentIR,
    Heading,
    ImageBlock,
    PageBreak,
    Paragraph,
    Table,
    TranscriptSegment,
)
from helixrag_core.models.document import ChunkKind

FR = (
    "Ceci est un paragraphe rédigé en français qui décrit le fonctionnement du "
    "pipeline d'ingestion des documents de la plateforme."
)
EN = (
    "The quick brown fox jumps over the lazy dog while the ingestion pipeline "
    "processes every document of the platform without any remote call."
)


def _para(text: str, section: list[str], page: int | None = None) -> Paragraph:
    return Paragraph(text=text, section_path=section, page=page)


def _long_paragraphs(count: int, section: list[str], tokens: int = 100) -> list[Paragraph]:
    """Paragraphes d'environ `tokens` tokens (heuristique len/4)."""
    word = "ingestion "
    text = (word * (tokens * 4 // len(word) + 1))[: tokens * 4].strip()
    return [_para(f"P{i:02d} {text}"[: tokens * 4], section) for i in range(count)]


# ── Regroupement et frontières ───────────────────────────────────────────────


def test_empty_ir_yields_no_chunk() -> None:
    assert chunk_ir(DocumentIR()) == []


def test_paragraphs_of_same_section_are_grouped() -> None:
    ir = DocumentIR(
        blocks=[
            Heading(level=1, text="Titre"),
            _para(FR, ["Titre"]),
            _para(FR, ["Titre"]),
        ]
    )
    chunks = chunk_ir(ir)
    assert len(chunks) == 1
    assert chunks[0].kind == ChunkKind.TEXT
    assert chunks[0].section_path == ["Titre"]


def test_section_change_flushes_chunk() -> None:
    ir = DocumentIR(
        blocks=[
            _para(FR, ["A"]),
            _para(FR, ["B"]),
        ]
    )
    chunks = chunk_ir(ir)
    assert [c.section_path for c in chunks] == [["A"], ["B"]]


def test_section_path_prefixes_embedded_text() -> None:
    ir = DocumentIR(blocks=[_para(FR, ["Titre", "Sous-titre"])])
    [chunk] = chunk_ir(ir)
    assert chunk.text.startswith("Titre > Sous-titre\n\n")
    assert FR in chunk.text


def test_target_max_is_respected_and_overlap_carries_last_paragraphs() -> None:
    # 20 paragraphes ~100 tokens : chaque chunk ≤ 800 tokens, et le chunk
    # suivant reprend le dernier paragraphe (budget 15 % de 800 = 120 tokens).
    paras = _long_paragraphs(20, ["Doc"])
    ir = DocumentIR(blocks=list(paras))
    chunks = chunk_ir(ir, target_tokens=(300, 800), overlap_ratio=0.15)
    assert len(chunks) > 1
    for chunk in chunks:
        body = chunk.text.split("\n\n", 1)[1]
        assert estimate_tokens(body) <= 800 + 120  # corps + tolérance overlap
    # Overlap : le premier paragraphe du chunk 2 est le dernier du chunk 1.
    first_body = chunks[0].text.split("\n\n", 1)[1]
    last_para_of_first = first_body.split("\n\n")[-1]
    second_body = chunks[1].text.split("\n\n", 1)[1]
    assert second_body.startswith(last_para_of_first)


def test_no_overlap_across_sections() -> None:
    paras_a = _long_paragraphs(3, ["A"])
    paras_b = _long_paragraphs(2, ["B"])
    ir = DocumentIR(blocks=list(paras_a) + list(paras_b))
    chunks = chunk_ir(ir)
    assert len(chunks) == 2
    body_b = chunks[1].text.split("\n\n", 1)[1]
    assert "P02" not in body_b  # dernier paragraphe de A absent de B


def test_oversized_single_paragraph_stays_whole() -> None:
    huge = "mot " * 2000  # ~2000 tokens > 800
    ir = DocumentIR(blocks=[_para(huge.strip(), ["S"])])
    chunks = chunk_ir(ir)
    assert len(chunks) == 1  # frontière de bloc : jamais coupé au milieu


# ── Tableaux et code : jamais coupés ─────────────────────────────────────────


def test_table_is_a_single_chunk_never_split() -> None:
    rows = [["Colonne A", "Colonne B"]] + [[f"valeur {i}", "x" * 200] for i in range(40)]
    ir = DocumentIR(
        blocks=[
            _para(FR, ["S"]),
            Table(rows=rows, section_path=["S"], page=2),
            _para(FR, ["S"]),
        ]
    )
    chunks = chunk_ir(ir)
    tables = [c for c in chunks if c.kind == ChunkKind.TABLE]
    assert len(tables) == 1
    table_chunk = tables[0]
    assert "| Colonne A | Colonne B |" in table_chunk.text
    assert "valeur 39" in table_chunk.text  # dernière ligne présente : non coupé
    assert table_chunk.page == 2
    assert table_chunk.text.startswith("S\n\n")


def test_code_block_is_a_single_chunk_never_split() -> None:
    code = "\n".join(f"def fonction_{i}():\n    return {i}" for i in range(200))
    ir = DocumentIR(blocks=[CodeBlock(text=code, language="python", section_path=["Code"])])
    chunks = chunk_ir(ir)
    assert len(chunks) == 1
    assert chunks[0].kind == ChunkKind.CODE
    assert "def fonction_199" in chunks[0].text
    assert estimate_tokens(chunks[0].text) > 800  # bien au-delà de la cible : intact


# ── Transcripts (fenêtres ~60 s) et images ───────────────────────────────────


def test_transcript_segments_grouped_in_60s_windows() -> None:
    ir = DocumentIR(
        blocks=[
            TranscriptSegment(text="Bonjour à tous.", t0=0.0, t1=30.0, speaker="SPEAKER_00"),
            TranscriptSegment(text="Merci, commençons.", t0=30.5, t1=59.0, speaker="SPEAKER_01"),
            TranscriptSegment(text="Passons au budget.", t0=62.0, t1=118.0, speaker="SPEAKER_00"),
        ]
    )
    chunks = chunk_ir(ir)
    assert [c.kind for c in chunks] == [ChunkKind.AV, ChunkKind.AV]
    first, second = chunks
    assert (first.t0, first.t1) == (0.0, 59.0)
    assert (second.t0, second.t1) == (62.0, 118.0)
    assert "SPEAKER_00" in first.text and "SPEAKER_01" in first.text
    assert "Bonjour à tous." in first.text and "Merci, commençons." in first.text


def test_image_block_becomes_image_chunk_with_ocr_caption_alt() -> None:
    ir = DocumentIR(
        blocks=[
            ImageBlock(ocr_text="Facture n°42", alt_text="Logo Omniscia", section_path=["Annexe"])
        ]
    )
    [chunk] = chunk_ir(ir)
    assert chunk.kind == ChunkKind.IMAGE
    assert "Facture n°42" in chunk.text and "Logo Omniscia" in chunk.text


def test_empty_image_block_is_skipped() -> None:
    ir = DocumentIR(blocks=[ImageBlock()])
    assert chunk_ir(ir) == []


# ── Pages et langue ──────────────────────────────────────────────────────────


def test_page_of_first_block_is_kept() -> None:
    ir = DocumentIR(
        blocks=[
            _para(FR, ["S"], page=1),
            PageBreak(page=2),
            _para(FR, ["S"], page=2),
        ]
    )
    [chunk] = chunk_ir(ir)  # même section : un seul chunk, page du 1er bloc
    assert chunk.page == 1


def test_language_detected_per_chunk() -> None:
    ir = DocumentIR(blocks=[_para(FR, ["A"]), _para(EN, ["B"]), _para("12345 --- 67890", ["C"])])
    chunks = chunk_ir(ir)
    assert [c.lang for c in chunks] == ["fr", "en", None]


def test_code_chunk_has_no_language() -> None:
    ir = DocumentIR(blocks=[CodeBlock(text="print('bonjour tout le monde')")])
    [chunk] = chunk_ir(ir)
    assert chunk.lang is None


def test_chunk_draft_fields() -> None:
    ir = DocumentIR(blocks=[_para(FR, ["S"], page=3)])
    [chunk] = chunk_ir(ir)
    assert isinstance(chunk, ChunkDraft)
    assert chunk.kind == ChunkKind.TEXT
    assert chunk.page == 3
    assert chunk.t0 is None and chunk.t1 is None
