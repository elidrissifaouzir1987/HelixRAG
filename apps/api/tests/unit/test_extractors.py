"""Tests des extracteurs sur les fixtures (T013).

- text.py (pur Python) : markdown structuré + txt brut.
- office.py (adaptateur ML) : délègue à FakeMLClient qui rejoue les IR fixtures.
- base.py : registre par extension, UnsupportedFormatError, doc_type.
"""

from pathlib import Path

import pytest

from helixrag_core.errors import UnsupportedFormatError
from helixrag_core.ingestion.extractors.base import (
    doc_type_for,
    get_extractor,
    is_supported,
)
from helixrag_core.ir import CodeBlock, Heading, Paragraph, Table
from helixrag_core.ml.client import FakeMLClient
from helixrag_core.models.document import DocType

FIXTURES = Path(__file__).parent.parent / "fixtures"


@pytest.fixture
def ml() -> FakeMLClient:
    return FakeMLClient(ir_fixtures_dir=FIXTURES)


# ── Registre ─────────────────────────────────────────────────────────────────


def test_doc_type_for_known_extensions() -> None:
    assert doc_type_for("a.pdf") == DocType.PDF
    assert doc_type_for("a.docx") == DocType.OFFICE
    assert doc_type_for("a.md") == DocType.TEXT
    assert doc_type_for("a.png") == DocType.IMAGE
    assert doc_type_for("a.mp3") == DocType.AUDIO
    assert doc_type_for("a.mp4") == DocType.VIDEO
    assert doc_type_for("a.py") == DocType.CODE


def test_is_supported_only_us1_formats() -> None:
    assert is_supported("x.md") and is_supported("x.pdf") and is_supported("x.xlsx")
    # US2/US3 : reconnus par doc_type mais pas encore ingérables → 415 à l'upload.
    assert not is_supported("x.png")
    assert not is_supported("x.mp3")
    assert not is_supported("x.unknown")


def test_get_extractor_rejects_unsupported() -> None:
    with pytest.raises(UnsupportedFormatError) as exc:
        get_extractor("archive.zip")
    assert exc.value.code == "unsupported_format"
    assert exc.value.status == 415


def test_doc_type_for_unknown_raises() -> None:
    with pytest.raises(UnsupportedFormatError):
        doc_type_for("file.xyz")


# ── Extracteur texte (pur Python) ────────────────────────────────────────────


async def test_markdown_extractor_structure(ml: FakeMLClient) -> None:
    data = (FIXTURES / "sample.md").read_bytes()
    extractor = get_extractor("sample.md")
    ir = await extractor.extract(data, "sample.md", ml=ml)

    headings = [b for b in ir.blocks if isinstance(b, Heading)]
    tables = [b for b in ir.blocks if isinstance(b, Table)]
    codes = [b for b in ir.blocks if isinstance(b, CodeBlock)]

    assert ir.metadata.title == "Guide d'ingestion"
    assert any(h.text == "Formats supportés" for h in headings)
    # section_path accumulé : le tableau est sous « Formats supportés ».
    assert tables and tables[0].section_path[-1] == "Formats supportés"
    assert tables[0].rows[0] == ["Format", "Extension", "Extracteur"]
    # Le bloc de code est capturé intact et jamais transformé en paragraphe.
    assert codes and "def ingest" in codes[0].text
    assert codes[0].language == "python"


async def test_txt_extractor_paragraphs(ml: FakeMLClient) -> None:
    data = (FIXTURES / "sample.txt").read_bytes()
    extractor = get_extractor("sample.txt")
    ir = await extractor.extract(data, "sample.txt", ml=ml)

    paragraphs = [b for b in ir.blocks if isinstance(b, Paragraph)]
    assert len(paragraphs) >= 2
    assert all(not isinstance(b, Table | Heading) for b in ir.blocks)


# ── Extracteur bureautique (adaptateur ML) ───────────────────────────────────


async def test_office_extractor_replays_ir_fixture(ml: FakeMLClient) -> None:
    data = (FIXTURES / "sample.pdf").read_bytes()
    extractor = get_extractor("sample.pdf")
    ir = await extractor.extract(data, "sample.pdf", ml=ml)

    assert ir.metadata.title == "Rapport trimestriel"
    assert ir.metadata.page_count == 2
    assert any(isinstance(b, Table) for b in ir.blocks)
    # Un tableau du PDF est bien présent avec son en-tête.
    table = next(b for b in ir.blocks if isinstance(b, Table))
    assert table.rows[0][0] == "Trimestre"


async def test_office_extractor_all_families(ml: FakeMLClient) -> None:
    for filename in ("sample.docx", "sample.pptx", "sample.xlsx"):
        data = (FIXTURES / filename).read_bytes()
        extractor = get_extractor(filename)
        ir = await extractor.extract(data, filename, ml=ml)
        assert ir.blocks, f"{filename} : IR vide"
