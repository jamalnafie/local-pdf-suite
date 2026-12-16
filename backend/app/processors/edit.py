"""Edit: text, images, annotations, highlights, shapes, signature, page numbers,
watermarks, metadata, redaction."""
from __future__ import annotations
import base64, io, math
from pathlib import Path
import pymupdf
from PIL import Image
from .common import open_pdf, save_pdf, PdfError

CM = 72.0  # 1 inch in PDF points


def _font_size(px: float) -> float:
    return px * CM / 96.0  # CSS px -> points


def add_text(src: Path, out: Path, items: list[dict], password: str = "") -> int:
    """items: [{page,x,y,text,size_px,color:[r,g,b],rotate,opacity}] (x,y in CSS px from top-left)."""
    doc = open_pdf(src, password)
    for it in items:
        page = doc[int(it["page"])]
        x = float(it["x"]) * CM / 96.0
        y = float(it["y"]) * CM / 96.0
        size = _font_size(float(it.get("size_px", 16)))
        color = [c / 255 for c in it.get("color", [0, 0, 0])]
        page.insert_text((x, y), str(it["text"]), fontsize=size, color=color,
                         rotate=int(it.get("rotate", 0)) // 90 * 90,
                         fill_opacity=float(it.get("opacity", 1.0)))
    save_pdf(doc, out)
    n = doc.page_count
    doc.close()
    return n


def add_image(src: Path, out: Path, items: list[dict], password: str = "") -> int:
    """items: [{page,x,y,w,h,img_b64}] px units."""
    doc = open_pdf(src, password)
    for it in items:
        page = doc[int(it["page"])]
        data = base64.b64decode(it["img_b64"])
        im = Image.open(io.BytesIO(data))
        if im.mode not in ("RGB", "RGBA", "L"):
            im = im.convert("RGBA")
        rect = pymupdf.Rect(
            float(it["x"]) * CM / 96.0, float(it["y"]) * CM / 96.0,
            (float(it["x"]) + float(it["w"])) * CM / 96.0,
            (float(it["y"]) + float(it["h"])) * CM / 96.0)
        page.insert_image(rect, stream=data, keep_proportion=True,
                          overlay=True)
    save_pdf(doc, out)
    n = doc.page_count
    doc.close()
    return n


def add_shapes(src: Path, out: Path, items: list[dict], password: str = "") -> int:
    """items: [{page,kind: rect|ellipse|line|arrow, x,y,w,h, stroke:[rgb], fill:[rgb]|null, width_px}]"""
    doc = open_pdf(src, password)
    s = CM / 96.0
    for it in items:
        page = doc[int(it["page"])]
        x, y = float(it["x"]) * s, float(it["y"]) * s
        w, h = float(it["w"]) * s, float(it["h"]) * s
        rect = pymupdf.Rect(x, y, x + w, y + h)
        stroke = [c / 255 for c in it.get("stroke", [0, 0, 0])]
        fill = it.get("fill")
        fill = [c / 255 for c in fill] if fill else None
        width = max(0.5, float(it.get("width_px", 2)) * s)
        kind = it["kind"]
        if kind == "rect":
            page.draw_rect(rect, color=stroke, fill=fill, width=width)
        elif kind == "ellipse":
            page.draw_oval(rect, color=stroke, fill=fill, width=width)
        elif kind == "line":
            page.draw_line(rect.tl, rect.br, color=stroke, width=width)
        elif kind == "arrow":
            page.draw_line(rect.tl, rect.br, color=stroke, width=width)
            page.draw_line(rect.br, rect.br + (-6, -6), color=stroke, width=width)
            page.draw_line(rect.br, rect.br + (-6, 6), color=stroke, width=width)
        else:
            raise PdfError(f"unknown shape kind {kind}")
    save_pdf(doc, out)
    n = doc.page_count
    doc.close()
    return n


def add_annotations(src: Path, out: Path, items: list[dict], password: str = "") -> int:
    """items: [{page,kind: highlight|underline|squiggly|strikeout|freehand|textbox|rect,x,y,w,h,color}]"""
    doc = open_pdf(src, password)
    s = CM / 96.0
    for it in items:
        page = doc[int(it["page"])]
        rect = pymupdf.Rect(float(it["x"]) * s, float(it["y"]) * s,
                            (float(it["x"]) + float(it.get("w", 0))) * s,
                            (float(it["y"]) + float(it.get("h", 0))) * s)
        kind = it["kind"]
        if kind == "highlight":
            a = page.add_highlight_annot([rect])
        elif kind == "underline":
            a = page.add_underline_annot([rect])
        elif kind == "squiggly":
            a = page.add_squiggly_annot([rect])
        elif kind == "strikeout":
            a = page.add_strikeout_annot([rect])
        elif kind == "freehand":
            pts = [pymupdf.Point(p[0] * s, p[1] * s) for p in it["points"]]
            a = page.add_freeline_annot(pts)
        elif kind == "textbox":
            a = page.add_text_annot((rect.x0, rect.y0), str(it.get("text", "")))
        elif kind == "rect":
            a = page.add_rect_annot(rect)
        else:
            raise PdfError(f"unknown annotation kind {kind}")
        col = it.get("color", [255, 213, 0])
        a.set_colors(stroke=[c / 255 for c in col])
        a.update()
    save_pdf(doc, out)
    n = doc.page_count
    doc.close()
    return n


def add_signature(src: Path, out: Path, items: list[dict], password: str = "") -> int:
    """Visual signature: stamped PNG drawn by the user."""
    return add_image(src, out, items, password)


def add_page_numbers(src: Path, out: Path, page_range: str = "all",
                     position: str = "bottom-center", start: int = 1,
                     format: str = "{n}", font_size_px: float = 12,
                     password: str = "") -> int:
    doc = open_pdf(src, password)
    s = CM / 96.0
    fs = _font_size(font_size_px)
    n_pages = doc.page_count
    for i in range(n_pages):
        page = doc[i]
        n = i + start
        label = format.replace("{n}", str(n)).replace("{total}", str(n_pages + start - 1))
        w = page.rect.width
        h = page.rect.height
        if position == "bottom-center":
            xy = (w / 2 - len(label) * fs * 0.3, h - 12 * s)
            ha = 0.5
        elif position == "bottom-right":
            xy = (w - 12 * s - len(label) * fs * 0.6, h - 12 * s)
        elif position == "bottom-left":
            xy = (12 * s, h - 12 * s)
        elif position == "top-center":
            xy = (w / 2 - len(label) * fs * 0.3, 16 * s)
        else:  # top-right default-ish
            xy = (w - 12 * s - len(label) * fs * 0.6, 16 * s)
        page.insert_text(xy, label, fontsize=fs)
    save_pdf(doc, out)
    n = doc.page_count
    doc.close()
    return n


def add_watermark(src: Path, out: Path, text: str = "", image_b64: str = "",
                  opacity: float = 0.3, position: str = "center",
                  rotation: float = 45.0, font_size_px: float = 48,
                  pages: str = "all", tile: bool = False,
                  password: str = "") -> int:
    doc = open_pdf(src, password)
    s = CM / 96.0
    targets = list(range(doc.page_count)) if pages == "all" else [
        int(p) - 1 for p in pages.split(",")]
    for i in targets:
        page = doc[i]
        w, h = page.rect.width, page.rect.height
        positions = _wm_positions(position, w, h, tile)
        for (cx, cy) in positions:
            if text:
                fs = _font_size(font_size_px)
                tw = len(text) * fs * 0.55
                x = cx - tw / 2
                y = cy + fs / 3
                page.insert_text((x, y), text, fontsize=fs, rotate=int(rotation) // 90 * 90,
                                 fill_opacity=opacity, color=(0.5, 0.5, 0.5))
            if image_b64:
                data = base64.b64decode(image_b64)
                im = Image.open(io.BytesIO(data))
                iw, ih = im.size
                scale = min(w / 3 / iw, h / 3 / ih) if min(iw, ih) else 1
                dw = iw * scale * CM / 72.0 / 96.0 * 96 or 100
                rect = pymupdf.Rect(cx - 100, cy - 100 * ih / iw if iw else cy - 100,
                                     cx + 100, cy + 100)
                page.insert_image(rect, stream=data, overlay=True,
                                  keep_aspect_ratio=True)
                # opacity for images: draw with blend mode is complex; apply page-level
                # we instead pre-apply alpha into a new PNG
        if image_b64 and text == "":
            pass
    save_pdf(doc, out)
    n = doc.page_count
    doc.close()
    return n


def _wm_positions(position: str, w: float, h: float, tile: bool):
    if tile:
        return [(x, y) for x in (w * .25, w * .75) for y in (h * .33, h * .66)]
    pos = {
        "center": (0.5, 0.5), "top-left": (0.15, 0.15), "top-right": (0.85, 0.15),
        "bottom-left": (0.15, 0.85), "bottom-right": (0.85, 0.85),
        "top-center": (0.5, 0.15), "bottom-center": (0.5, 0.85),
    }.get(position, (0.5, 0.5))
    return [(w * pos[0], h * pos[1])]


def redact(src: Path, out: Path, items: list[dict], password: str = "") -> dict:
    """Permanent redaction over given regions (px). Content destroyed, not covered."""
    doc = open_pdf(src, password)
    s = CM / 96.0
    applied = 0
    for it in items:
        page = doc[int(it["page"])]
        rect = pymupdf.Rect(float(it["x"]) * s, float(it["y"]) * s,
                            (float(it["x"]) + float(it["w"])) * s,
                            (float(it["y"]) + float(it["h"])) * s)
        page.add_redact_annot(rect, fill=(0, 0, 0))
        applied += 1
    for page in doc:
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                              graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
                              text=pymupdf.PDF_REDACT_TEXT_REMOVE)
    save_pdf(doc, out)
    n = doc.page_count
    doc.close()
    return {"redacted_regions": applied, "pages": n}


def edit_metadata(src: Path, out: Path, fields: dict, password: str = "") -> dict:
    doc = open_pdf(src, password)
    meta = doc.metadata
    for k in ("title", "author", "subject", "keywords", "creator", "producer"):
        if k in fields:
            meta[k] = fields[k]
    doc.set_metadata(meta)
    save_pdf(doc, out)
    out_meta = doc.metadata
    doc.close()
    return {"updated": [k for k in fields if k in
                        ("title", "author", "subject", "keywords", "creator", "producer")],
            "metadata": out_meta}
