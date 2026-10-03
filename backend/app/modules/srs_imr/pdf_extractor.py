from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

from .schemas import SourceDocument


@dataclass(slots=True)
class ExtractedPage:
    page_number: int
    text: str


@dataclass(slots=True)
class ExtractedDocument:
    source: SourceDocument
    pages: list[ExtractedPage] = field(default_factory=list)
    raw_text: str = ""


class PdfExtractor:
    """Extract text from a local SRS report PDF using PyMuPDF."""

    def extract(self, source: SourceDocument, pdf_path: str | None = None) -> ExtractedDocument:
        if pdf_path is None:
            raise ValueError("A local PDF path is required to extract the SRS report.")

        with pymupdf.open(Path(pdf_path)) as pdf:
            pages = [
                ExtractedPage(page_number=index, text=page.get_text("text"))
                for index, page in enumerate(pdf, start=1)
            ]

        return ExtractedDocument(
            source=source,
            pages=pages,
            raw_text="\n".join(page.text for page in pages),
        )
