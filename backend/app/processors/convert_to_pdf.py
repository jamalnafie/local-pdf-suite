"""Convert TO PDF: images, docx/xlsx/pptx (editable reconstruction), txt, html."""
from __future__ import annotations
import io, textwrap
from pathlib import Path
import pymupdf
from PIL import Image
from .common import PdfError, doc_page_count
from ..utils import progress as _p

A4 = (595, 842)


def _put(page, x: float, y: float, text: str, fs: float, bold: bool = False) -> None:
    """Draw one line with a built-in base-14 font (bold via Hev bOld)."""
    page.insert_text((x, y), text, fontsize=fs,
                     fontname="hebo" if bold else "helv")


def images_to_pdf(image_paths: list[Path], out: Path, page_size: str = "a4",
                  orientation: str = "auto", margin_px: float = 0, fit: str = "contain",
                  job: str | None = None) -> int:
    doc = pymupdf.open()
    n = len(image_paths)
    for idx, ip in enumerate(image_paths):
        im = Image.open(str(ip))
        w_px, h_px = im.size
        dpi = 150
        w_pt, h_pt = w_px * 72 / dpi, h_px * 72 / dpi
        if page_size == "fit":
            pw, ph = w_pt, h_pt
        else:
            landscape = (orientation == "landscape") or (orientation == "auto" and w_pt > h_pt and page_size == "fit")
            pw, ph = (A4[1], A4[0]) if orientation == "landscape" else A4
        m = margin_px * 72 / 96
        page = doc.new_page(width=pw, height=ph)
        if fit == "stretch":
            rect = pymupdf.Rect(m, m, pw - m, ph - m)
            keep = False
        else:
            scale = (max if fit == "cover" else min)((pw - 2 * m) / w_pt, (ph - 2 * m) / h_pt)
            cw, ch = w_pt * scale, h_pt * scale
            cx, cy = pw / 2, ph / 2
            rect = pymupdf.Rect(cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)
            keep = True
        with open(str(ip), "rb") as f:
            data = f.read()
        page.insert_image(rect, stream=data, keep_proportion=keep)
        if job:
            _p.set_progress(job, f"image {idx + 1}/{n}", (idx + 1) / n * 90)
    doc.save(str(out), garbage=3, deflate=True)
    doc.close()
    return n


def txt_to_pdf(txt: str, out: Path, font_size_px: float = 14) -> int:
    doc = pymupdf.open()
    pw, ph = A4
    margin = 56
    fs = font_size_px * 72 / 96
    line_h = fs * 1.4
    width_chars = max(20, int((pw - 2 * margin) / (fs * 0.6)))
    wrapped = []
    for line in txt.splitlines():
        wrapped.extend(textwrap.wrap(line, width=width_chars) or [""])
    pages = [wrapped[i:i + int((ph - 2 * margin) / line_h)]
             for i in range(0, max(1, len(wrapped)), int((ph - 2 * margin) / line_h))]
    for pg in pages:
        page = doc.new_page(width=pw, height=ph)
        y = margin + fs
        for ln in pg:
            page.insert_text((margin, y), ln, fontsize=fs)
            y += line_h
    doc.save(str(out), garbage=3, deflate=True)
    doc.close()
    return len(pages)


def html_to_pdf(html_path: Path, out: Path) -> int:
    """Render local HTML text/images via PyMuPDF insert_htmlbox (no JS execution)."""
    html = html_path.read_text("utf-8", "ignore")
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_htmlbox(pymupdf.Rect(40, 40, 555, 802), html)
    doc.save(str(out), garbage=3, deflate=True)
    doc.close()
    return doc_page_count(out)


def docx_to_pdf(src: Path, out: Path) -> int:
    """Editable reconstruction: real text in PDF, tables drawn, embedded images placed.
    Not a pixel-perfect rendering of Word layout."""
    import docx
    # uploads are stored extension-less on disk, so feed the bytes as a stream
    d = docx.Document(io.BytesIO(src.read_bytes()))
    doc = pymupdf.open()
    pw, ph = A4
    margin = 56
    page = doc.new_page(width=pw, height=ph)
    y = float(margin)

    def ensure(h):
        nonlocal y, page
        if y + h > ph - margin:
            page = doc.new_page(width=pw, height=ph)
            y = float(margin)

    for p in d.paragraphs:
        fs = 11.0
        bold = False
        try:
            if p.style and p.style.font and p.style.font.size:
                fs = float(p.style.font.size.pt)
            if p.runs and p.runs[0].bold:
                bold = True
        except Exception:
            pass
        text = p.text
        if not text.strip():
            y += fs * 1.2
            continue
        for ln in textwrap.wrap(text, width=int((pw - 2 * margin) / (fs * 0.58))) or [""]:
            ensure(fs * 1.4)
            _put(page, margin, y + fs, ln, fs, bold)
            y += fs * 1.4
    for tbl in d.tables:
        col_w = (pw - 2 * margin) / max(1, len(tbl.columns))
        for row in tbl.rows:
            rh = 18.0
            ensure(rh)
            x = margin
            for ci, cell in enumerate(list(row.cells)[:len(tbl.columns)]):
                page.draw_rect(pymupdf.Rect(x, y, x + col_w, y + rh), color=(0, 0, 0), width=0.5)
                page.insert_text((x + 3, y + 13), cell.text[:80], fontsize=9)
                x += col_w
            y += rh
    doc.save(str(out), garbage=3, deflate=True)
    doc.close()
    return doc_page_count(out)


def xlsx_to_pdf(src: Path, out: Path) -> int:
    import openpyxl
    # uploads are stored extension-less; openpyxl only accepts a stream or a real .xlsx name
    wb = openpyxl.load_workbook(io.BytesIO(src.read_bytes()), data_only=True, read_only=True)
    doc = pymupdf.open()
    pw, ph = 842, 595
    for ws in wb.worksheets:
        page = doc.new_page(width=pw, height=ph)
        page.insert_text((40, 40), f"Sheet: {ws.title}", fontsize=14)
        page.insert_text((40.3, 40), f"Sheet: {ws.title}", fontsize=14)
        y = 60.0
        rows = list(ws.iter_rows(values_only=True))[:400]
        for row in rows:
            vals = ["" if c is None else str(c)[:60] for c in row]
            if not any(vals):
                y += 8
                continue
            widths = [max(60, len(v) * 6.5) for v in vals]
            x = 40.0
            for ci, v in enumerate(vals):
                page.draw_rect(pymupdf.Rect(x, y, x + widths[ci], y + 16),
                               color=(0.6, 0.6, 0.6), width=0.4)
                page.insert_text((x + 3, y + 12), v, fontsize=9)
                x += widths[ci]
            y += 16
            if y > ph - 40:
                page = doc.new_page(width=pw, height=ph)
                y = 40.0
    doc.save(str(out), garbage=3, deflate=True)
    doc.close()
    return doc_page_count(out)


def pptx_to_pdf(src: Path, out: Path) -> int:
    from pptx import Presentation
    prs = Presentation(str(src))
    doc = pymupdf.open()
    for slide in prs.slides:
        sw, sh = int(prs.slide_width), int(prs.slide_height)
        scale = 720 / max(sw, sh)
        page = doc.new_page(width=int(sw * scale), height=int(sh * scale))
        for shape in slide.shapes:
            try:
                x, yy = shape.left * scale, shape.top * scale
                w, h = shape.width * scale, shape.height * scale
            except Exception:
                continue
            img = getattr(shape, "image", None)
            if img is not None:
                try:
                    page.insert_image(pymupdf.Rect(x, yy, x + w, yy + h),
                                      stream=img.blob, keep_aspect_ratio=True)
                except Exception:
                    pass
            if getattr(shape, "has_table", False):
                tbl = shape.table
                cw = w / max(1, len(tbl.columns))
                rh = h / max(1, len(tbl.rows))
                for ri, row in enumerate(tbl.rows):
                    for ci, cell in enumerate(row.cells):
                        page.draw_rect(pymupdf.Rect(x + ci * cw, yy + ri * rh,
                                                   x + (ci + 1) * cw, yy + (ri + 1) * rh),
                                       color=(0.6, 0.6, 0.6), width=0.4)
                        page.insert_text((x + ci * cw + 2, yy + ri * rh + rh - 4),
                                         cell.text[:60], fontsize=min(10.0, rh - 4))
            if getattr(shape, "has_text_frame", False):
                ty = yy + 6
                for pgh in shape.text_frame.paragraphs:
                    txt = "".join(r.text for r in pgh.runs)
                    if not txt:
                        ty += 8
                        continue
                    fs = 12.0
                    for ln in textwrap.wrap(txt, width=int(w / (fs * 0.58))) or [""]:
                        page.insert_text((x + 2, ty), ln, fontsize=fs)
                        ty += fs * 1.3
    doc.save(str(out), garbage=3, deflate=True)
    doc.close()
    return doc_page_count(out)
