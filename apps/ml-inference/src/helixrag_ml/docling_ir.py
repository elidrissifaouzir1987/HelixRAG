"""Mapping DoclingDocument → DocumentIR (helixrag_core.ir) — research R10.

Le service retourne directement l'IR JSON ; core ne voit jamais docling.
Le mapping est volontairement défensif (comparaison par label) pour tolérer
les évolutions mineures de docling-core.
"""

from __future__ import annotations

from typing import Any

from helixrag_core.ir import (
    DocumentIR,
    Heading,
    ImageBlock,
    IRMetadata,
    PageBreak,
    Paragraph,
    Table,
)

_HEADING_LABELS = {"section_header", "title"}
_SKIP_LABELS = {"page_header", "page_footer", "footnote"}  # bruit de mise en page


def _first_page(item: Any) -> int | None:
    prov = getattr(item, "prov", None) or []
    for p in prov:
        page_no = getattr(p, "page_no", None)
        if page_no is not None:
            return int(page_no)
    return None


def _table_rows(item: Any) -> list[list[str]]:
    data = getattr(item, "data", None)
    grid = getattr(data, "grid", None) or []
    rows: list[list[str]] = []
    for row in grid:
        rows.append([str(getattr(cell, "text", "") or "").strip() for cell in row])
    return rows


def _table_caption(item: Any, doc: Any) -> str | None:
    try:
        caption = item.caption_text(doc)
        return caption or None
    except Exception:
        return None


def docling_to_ir(doc: Any, *, mime_type: str | None = None) -> DocumentIR:
    """Convertit un DoclingDocument en DocumentIR (headings, paragraphes, tableaux…)."""
    blocks: list[Any] = []
    warnings: list[str] = []
    section_stack: list[tuple[int, str]] = []  # (niveau, texte)
    current_page: int | None = None
    title: str | None = None

    for item, _level in doc.iterate_items():
        label = str(getattr(item, "label", "") or "").lower()
        if label in _SKIP_LABELS:
            continue

        page = _first_page(item)
        if page is not None and current_page is not None and page != current_page:
            blocks.append(PageBreak(page=page, section_path=[s for _, s in section_stack]))
        if page is not None:
            current_page = page

        section_path = [s for _, s in section_stack]

        if label in _HEADING_LABELS:
            text = str(getattr(item, "text", "") or "").strip()
            if not text:
                continue
            if label == "title":
                level = 1
                if title is None:
                    title = text
            else:
                # SectionHeaderItem.level est 1-based ; on le décale sous le titre.
                level = min(6, max(1, int(getattr(item, "level", 1) or 1)))
            while section_stack and section_stack[-1][0] >= level:
                section_stack.pop()
            blocks.append(
                Heading(
                    level=level,
                    text=text,
                    page=page,
                    section_path=[s for _, s in section_stack],
                )
            )
            section_stack.append((level, text))
            continue

        if label == "table":
            rows = _table_rows(item)
            if rows:
                blocks.append(
                    Table(
                        rows=rows,
                        caption=_table_caption(item, doc),
                        page=page,
                        section_path=section_path,
                    )
                )
            continue

        if label == "picture":
            blocks.append(ImageBlock(page=page, section_path=section_path))
            continue

        # Tout le reste (text, paragraph, list_item, caption, code, formula…)
        text = str(getattr(item, "text", "") or "").strip()
        if not text:
            continue
        if label == "list_item":
            text = f"- {text}"
        blocks.append(Paragraph(text=text, page=page, section_path=section_path))

    pages = getattr(doc, "pages", None) or {}
    page_count = len(pages) or None
    # PAS de repli sur doc.name : docling y met le nom du fichier TEMPORAIRE côté
    # serveur ; le pipeline core retombe sur le nom de fichier ORIGINAL si None.
    metadata = IRMetadata(
        title=title,
        mime_type=mime_type,
        page_count=page_count,
    )
    return DocumentIR(metadata=metadata, blocks=blocks, warnings=warnings)
