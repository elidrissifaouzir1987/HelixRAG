"""Générateur des fixtures d'ingestion synthétiques (T003).

Toutes les fixtures sont petites, committées et 100 % synthétiques (aucun document
personnel réel — constitution, contraintes transverses). Deux familles :

1. **Fichiers sources réels** légers, lisibles par un extracteur PUR PYTHON en test :
   `sample.md`, `sample.txt`, `corrupted.pdf` (octets invalides → échec propre).

2. **Fixtures IR** pour `FakeMLClient.extract_document` : pour les formats bureautiques
   (pdf/docx/pptx/xlsx), c'est le service `ml-inference` (docling) qui produirait le
   DocumentIR en réel (R10). En test, `FakeMLClient` rejoue `<filename>.ir.json`. On
   committe donc un binaire factice (quelques Ko, jamais lu par FakeML) + son `.ir.json`
   de référence, généré ici via le VRAI schéma `helixrag_core.ir` (zéro drift).

Régénération : `uv run python apps/api/tests/fixtures/make_fixtures.py`
Les `.ir.json` réels (issus de docling) seront enregistrés en 002/T019 lors de la
validation live ; ceux-ci en sont des équivalents structurels déterministes.
"""

from __future__ import annotations

from pathlib import Path

from helixrag_core.ir import (
    DocumentIR,
    Heading,
    IRMetadata,
    PageBreak,
    Paragraph,
    Table,
)

HERE = Path(__file__).parent

_LOREM_FR = (
    "Le pipeline d'ingestion transforme chaque document en une représentation "
    "intermédiaire structurée, puis en passages consultables ancrés dans leur "
    "section et leur page d'origine, sans aucune requête sortante."
)
_LOREM_EN = (
    "The ingestion pipeline turns every document into a structured intermediate "
    "representation and then into retrievable passages anchored to their section "
    "and page, without any outbound network call whatsoever."
)


# ── 1. Fichiers sources réels (extracteurs purs Python) ──────────────────────

SAMPLE_MD = """\
# Guide d'ingestion

Ce document décrit le fonctionnement du pipeline d'ingestion multimodale.

## Formats supportés

Les formats bureautiques sont pris en charge par le service d'analyse local.

| Format | Extension | Extracteur |
| --- | --- | --- |
| PDF | .pdf | office |
| Markdown | .md | text |

## Exemple de code

```python
def ingest(path: str) -> None:
    return None
```

Fin du document.
"""

SAMPLE_TXT = (
    "Note interne sur l'ingestion.\n\n"
    "Ce fichier texte brut ne contient aucune structure : chaque paragraphe "
    "devient un passage.\n\n"
    "Second paragraphe pour vérifier le regroupement.\n"
)


def _write_sources() -> None:
    # newline="\n" : fixtures committées en LF (portable, indépendant de l'OS).
    (HERE / "sample.md").write_text(SAMPLE_MD, encoding="utf-8", newline="\n")
    (HERE / "sample.txt").write_text(SAMPLE_TXT, encoding="utf-8", newline="\n")
    # corrupted.pdf : en-tête PDF plausible suivi d'octets invalides → l'extracteur
    # office (via ML en réel, via FakeML en test qui n'a PAS de .ir.json) échoue proprement.
    (HERE / "corrupted.pdf").write_bytes(b"%PDF-1.4\n\x00\x01\x02corrupted\xff\xfe not a pdf")


# ── 2. Binaires factices + IR de référence (rejoués par FakeMLClient) ─────────


def _dummy_binary(marker: bytes) -> bytes:
    # Quelques Ko non-vides ; FakeMLClient ne lit JAMAIS ce contenu (il lit le .ir.json).
    return marker + b"\x00SYNTHETIC-FIXTURE\x00" * 128


def _pdf_ir() -> DocumentIR:
    return DocumentIR(
        metadata=IRMetadata(
            title="Rapport trimestriel",
            author="Équipe Omniscia",
            created="2026-01-15",
            language="fr",
            mime_type="application/pdf",
            page_count=2,
        ),
        blocks=[
            Heading(level=1, text="Introduction", page=1, section_path=["Introduction"]),
            Paragraph(text=_LOREM_FR, page=1, section_path=["Introduction"]),
            Paragraph(text=_LOREM_FR, page=1, section_path=["Introduction"]),
            Heading(
                level=2,
                text="Résultats",
                page=1,
                section_path=["Introduction", "Résultats"],
            ),
            Table(
                rows=[
                    ["Trimestre", "Chiffre d'affaires", "Marge"],
                    ["T1", "120", "18 %"],
                    ["T2", "135", "21 %"],
                ],
                page=1,
                section_path=["Introduction", "Résultats"],
                caption="Résultats financiers",
            ),
            PageBreak(page=2),
            Heading(level=1, text="Conclusion", page=2, section_path=["Conclusion"]),
            Paragraph(text=_LOREM_EN, page=2, section_path=["Conclusion"]),
        ],
    )


def _docx_ir() -> DocumentIR:
    return DocumentIR(
        metadata=IRMetadata(
            title="Note de service",
            author="Direction",
            language="fr",
            mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        blocks=[
            Heading(level=1, text="Objet", section_path=["Objet"]),
            Paragraph(text=_LOREM_FR, section_path=["Objet"]),
            Heading(level=1, text="Détail", section_path=["Détail"]),
            Paragraph(text=_LOREM_FR, section_path=["Détail"]),
            Table(
                rows=[["Poste", "Montant"], ["Licences", "4 200"], ["Support", "1 100"]],
                section_path=["Détail"],
            ),
        ],
    )


def _pptx_ir() -> DocumentIR:
    return DocumentIR(
        metadata=IRMetadata(
            title="Présentation produit",
            language="fr",
            mime_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            page_count=2,
        ),
        blocks=[
            Heading(level=1, text="Vision", page=1, section_path=["Vision"]),
            Paragraph(text="Une base de connaissances vivante et locale.", page=1,
                      section_path=["Vision"]),
            # Notes du présentateur : préservées comme paragraphe (FR-003).
            Paragraph(
                text="Note du présentateur : insister sur le fonctionnement hors-ligne.",
                page=1,
                section_path=["Vision", "Notes"],
            ),
            PageBreak(page=2),
            Heading(level=1, text="Feuille de route", page=2, section_path=["Feuille de route"]),
            Paragraph(text=_LOREM_EN, page=2, section_path=["Feuille de route"]),
        ],
    )


def _xlsx_ir() -> DocumentIR:
    return DocumentIR(
        metadata=IRMetadata(
            title="Budget",
            language="fr",
            mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        blocks=[
            Heading(level=1, text="Feuille1", section_path=["Feuille1"]),
            Table(
                rows=[
                    ["Catégorie", "Prévu", "Réalisé"],
                    ["Infrastructure", "10 000", "9 400"],
                    ["Modèles", "0", "0"],
                    ["Total", "10 000", "9 400"],
                ],
                section_path=["Feuille1"],
            ),
        ],
    )


def _write_office_fixtures() -> None:
    for stem, marker, builder in (
        ("sample.pdf", b"%PDF-1.7\n", _pdf_ir),
        ("sample.docx", b"PK\x03\x04", _docx_ir),
        ("sample.pptx", b"PK\x03\x04", _pptx_ir),
        ("sample.xlsx", b"PK\x03\x04", _xlsx_ir),
    ):
        (HERE / stem).write_bytes(_dummy_binary(marker))
        ir = builder()
        (HERE / f"{stem}.ir.json").write_text(
            ir.model_dump_json(indent=2), encoding="utf-8"
        )


def main() -> None:
    _write_sources()
    _write_office_fixtures()
    print(f"Fixtures écrites dans {HERE}")


if __name__ == "__main__":
    main()
