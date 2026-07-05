"""Extracteur bureautique — adaptateur du service ml-inference (R10, T013).

docling (PDF natif/scanné + OCR fallback, DOCX, PPTX notes, XLSX tableaux) vit
dans `apps/ml-inference` car il dépend de torch. Cet extracteur n'est qu'un mince
adaptateur : il délègue à `POST /extract/document` via le MLClient, qui retourne
directement le DocumentIR. En test, `FakeMLClient` rejoue une fixture IR committée.
"""

from __future__ import annotations

from helixrag_core.ir import DocumentIR
from helixrag_core.ml.client import MLClientProtocol
from helixrag_core.models.document import DocType


class OfficeExtractor:
    def __init__(self, doc_type: DocType) -> None:
        self.doc_type = doc_type

    async def extract(
        self, data: bytes, filename: str, *, ml: MLClientProtocol
    ) -> DocumentIR:
        return await ml.extract_document(data, filename)
