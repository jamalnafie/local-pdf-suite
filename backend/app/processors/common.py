"""Shared PDF open/save helpers."""
from __future__ import annotations
import pymupdf
from pathlib import Path


class PdfError(Exception):
    pass


def open_pdf(path: Path, password: str = "") -> pymupdf.Document:
    doc = pymupdf.open(str(path))
    if doc.needs_pass:
        if not password or doc.authenticate(password) == 0:
            doc.close()
            raise PdfError("document is encrypted; a valid password is required")
    return doc


def save_pdf(doc: pymupdf.Document, out_path: Path, **kw) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path), garbage=3, deflate=True, **kw)


def pages_of(path: Path, password: str = "") -> int:
    doc = pymupdf.open(str(path))
    n = doc.page_count
    doc.close()
    return n


def doc_page_count(path: Path) -> int:
    return pages_of(path)


def render_png(path: Path, page: int = 0, dpi: int = 100, password: str = "") -> bytes:
    doc = pymupdf.open(str(path))
    if doc.needs_pass and not doc.authenticate(password):
        doc.close()
        raise PdfError("document is encrypted; a valid password is required")
    pg = doc[min(max(page, 0), doc.page_count - 1)]
    pix = pg.get_pixmap(dpi=dpi, alpha=False)
    data = pix.tobytes("png")
    doc.close()
    return data
