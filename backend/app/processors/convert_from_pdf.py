"""Convert FROM PDF: images, embedded images, txt, docx, xlsx, pptx."""
from __future__ import annotations
from pathlib import Path
import pymupdf
from .common import PdfError, open_pdf


def pdf_to_images(src: Path, out_dir: Path, fmt: str = "jpg", dpi: int = 150,
                  job: str | None = None) -> list[Path]:
    from ..utils import progress as _p
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = open_pdf(src)
    n = doc.page_count
    out: list[Path] = []
    for i in range(n):
        pix = doc[i].get_pixmap(dpi=dpi, alpha=False)
        p = out_dir / f"page_{i + 1:03d}.{fmt}"
        pix.save(str(p))
        out.append(p)
        _p.set_progress(job, f"page {i + 1}/{n}", (i + 1) / n * 90)
    doc.close()
    return out


def extract_images(src: Path, out_dir: Path) -> list[Path]:
    """Extract *embedded* images (raw originals), skipping tiny ones."""
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = open_pdf(src)
    seen: set[int] = set()
    out: list[Path] = []
    idx = 0
    for page in doc:
        for img in page.get_images(full=True):
            xref = img[0]
            if xref in seen:
                continue
            seen.add(xref)
            try:
                raw = doc.extract_image(xref)
            except Exception:
                continue
            if raw["ext"] == "smask":
                continue
            idx += 1
            p = out_dir / f"image_{idx:03d}.{raw['ext']}"
            p.write_bytes(raw["image"])
            out.append(p)
    doc.close()
    return out


def pdf_to_txt(src: Path, out: Path) -> str:
    doc = open_pdf(src)
    parts = [doc[i].get_text("text") for i in range(doc.page_count)]
    doc.close()
    txt = "\n".join(parts)
    out.write_text(txt, "utf-8")
    return txt


def pdf_to_docx(src: Path, out: Path) -> None:
    """Editable DOCX via pdf2docx (layout-aware)."""
    try:
        from pdf2docx import Converter
        cv = Converter(str(src))
        cv.convert(str(out))
        cv.close()
    except Exception as exc:
        raise PdfError(f"pdf2docx failed: {exc}")
    if not out.exists():
        raise PdfError("pdf2docx produced no output")


def pdf_to_pptx(src: Path, out: Path) -> int:
    """Image-based slides + extracted text as editable text box."""
    from pptx import Presentation
    from pptx.util import Inches
    import io
    prs = Presentation()
    prs.slide_width = Inches(10)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]
    doc = open_pdf(src)
    for i in range(doc.page_count):
        pix = doc[i].get_pixmap(dpi=150, alpha=False)
        slide = prs.slides.add_slide(blank)
        stream = io.BytesIO(pix.tobytes("png"))
        slide.shapes.add_picture(stream, 0, 0, width=prs.slide_width, height=prs.slide_height)
        tb = slide.shapes.add_textbox(Inches(0.1), Inches(7.2), Inches(9.8), Inches(0.25))
        tb.text_frame.text = doc[i].get_text("text")[:2000].replace("\n", " ")
    prs.save(str(out))
    doc.close()
    return len(prs.slides)


def pdf_to_xlsx(src: Path, out: Path) -> int:
    """Tables detected with pdfplumber; falls back to plain text rows."""
    import pdfplumber
    import openpyxl
    wb = openpyxl.Workbook()
    n_tables = 0
    with pdfplumber.open(str(src)) as pdf:
        for pi, page in enumerate(pdf.pages):
            tables = page.extract_tables()
            for t in tables:
                ws = wb.create_sheet(f"p{pi + 1}_t{n_tables + 1}")
                for row in t:
                    ws.append([("" if c is None else str(c)) for c in row])
                n_tables += 1
    if n_tables == 0:
        ws = wb.active
        ws.title = "text"
        with pdfplumber.open(str(src)) as pdf:
            for page in pdf.pages:
                for line in (page.extract_text() or "").splitlines():
                    ws.append([line])
    wb.save(str(out))
    return n_tables if n_tables else -1
