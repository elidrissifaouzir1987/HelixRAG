"""Extracteur pur Python pour Markdown et texte brut (T013).

Markdown : titres `#` → Heading + accumulation du section_path ; fences ``` →
CodeBlock ; tableaux `| … |` → Table ; le reste → Paragraph.
Texte brut : chaque bloc séparé par une ligne vide → Paragraph.
Aucune dépendance externe : garantit l'ingestion 100 % locale (FR-006).
"""

from __future__ import annotations

from helixrag_core.ir import (
    Block,
    CodeBlock,
    DocumentIR,
    Heading,
    IRMetadata,
    Paragraph,
    Table,
)
from helixrag_core.ml.client import MLClientProtocol
from helixrag_core.models.document import DocType


class TextExtractor:
    doc_type = DocType.TEXT

    async def extract(
        self, data: bytes, filename: str, *, ml: MLClientProtocol
    ) -> DocumentIR:
        # Normalise les fins de ligne (CRLF/CR → LF) pour un découpage portable.
        text = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        if filename.lower().endswith((".md", ".markdown")):
            blocks = _parse_markdown(text)
        else:
            blocks = _parse_plain(text)
        title = _first_heading(blocks) or filename
        return DocumentIR(
            metadata=IRMetadata(
                title=title, mime_type="text/markdown" if blocks else "text/plain"
            ),
            blocks=blocks,
        )


def _first_heading(blocks: list[Block]) -> str | None:
    for block in blocks:
        if isinstance(block, Heading):
            return block.text
    return None


def _parse_plain(text: str) -> list[Block]:
    blocks: list[Block] = []
    for para in text.split("\n\n"):
        stripped = para.strip()
        if stripped:
            blocks.append(Paragraph(text=stripped))
    return blocks


def _parse_markdown(text: str) -> list[Block]:
    blocks: list[Block] = []
    section_path: list[str] = []
    lines = text.splitlines()
    i = 0
    n = len(lines)
    para_buffer: list[str] = []

    def flush_para() -> None:
        if para_buffer:
            body = "\n".join(para_buffer).strip()
            if body:
                blocks.append(Paragraph(text=body, section_path=list(section_path)))
            para_buffer.clear()

    while i < n:
        line = lines[i]
        stripped = line.strip()

        # Titre ATX (# … ######)
        if stripped.startswith("#"):
            flush_para()
            level = len(stripped) - len(stripped.lstrip("#"))
            title = stripped[level:].strip()
            level = min(max(level, 1), 6)
            section_path = [*section_path[: level - 1], title]
            blocks.append(
                Heading(level=level, text=title, section_path=list(section_path))
            )
            i += 1
            continue

        # Bloc de code délimité par une fence ``` ou ~~~
        if stripped.startswith("```") or stripped.startswith("~~~"):
            flush_para()
            fence = stripped[:3]
            language = stripped[3:].strip() or None
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith(fence):
                code_lines.append(lines[i])
                i += 1
            i += 1  # saute la fence de fermeture
            blocks.append(
                CodeBlock(
                    text="\n".join(code_lines),
                    language=language,
                    section_path=list(section_path),
                )
            )
            continue

        # Tableau Markdown : ligne pipe suivie d'une ligne de séparation ---
        if (
            stripped.startswith("|")
            and i + 1 < n
            and _is_separator_row(lines[i + 1])
        ):
            flush_para()
            rows: list[list[str]] = [_split_row(stripped)]
            i += 2  # saute l'en-tête + le séparateur
            while i < n and lines[i].strip().startswith("|"):
                rows.append(_split_row(lines[i].strip()))
                i += 1
            blocks.append(Table(rows=rows, section_path=list(section_path)))
            continue

        # Ligne vide → fin de paragraphe ; sinon accumule.
        if not stripped:
            flush_para()
        else:
            para_buffer.append(line)
        i += 1

    flush_para()
    return blocks


def _is_separator_row(line: str) -> bool:
    stripped = line.strip()
    if not stripped.startswith("|"):
        return False
    cells = _split_row(stripped)
    return bool(cells) and all(set(c) <= {"-", ":", " "} and "-" in c for c in cells)


def _split_row(line: str) -> list[str]:
    parts = line.strip().strip("|").split("|")
    return [p.strip() for p in parts]
