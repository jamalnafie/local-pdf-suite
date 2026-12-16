"""Optimize: compression levels, image recompression, metadata strip, repair, size report."""
from __future__ import annotations
import io
from pathlib import Path
import pikepdf
import pymupdf
from PIL import Image
from .common import PdfError


def _recompress_images(doc: pymupdf.Document, quality: int, max_scale: float) -> int:
    """Re-encode embedded JPEG/PNG images smaller. Returns count replaced."""
    replaced = 0
    seen: set[int] = set()
    for page in doc:
        for img in page.get_images(full=True):
            xref = img[0]
            if xref in seen:
                continue
            seen.add(xref)
            try:
                raw = doc.extract_image(xref)
                data = raw["image"]
                ext = raw["ext"]
                if ext not in ("jpeg", "png"):
                    continue
                im = Image.open(io.BytesIO(data))
                w, h = im.size
                im = im.convert("RGB") if im.mode not in ("RGB", "L") else im
                if max_scale < 1.0 and max(w, h) > 400:
                    nw, nh = int(w * max_scale), int(h * max_scale)
                    im = im.resize((max(nw, 1), max(nh, 1)), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, format="JPEG", quality=quality, optimize=True)
                new_bytes = buf.getvalue()
                if len(new_bytes) < len(data):
                    page.replace_image(xref, stream=new_bytes)
                    replaced += 1
            except Exception:
                continue
    return replaced


def optimize_pdf(src: Path, out: Path, level: str = "medium",
                 strip_metadata: bool = False, password: str = "") -> dict:
    """pikepdf-based optimization with optional image recompression via PyMuPDF.
    Returns {original_size, new_size, percent_saved, images_optimized}."""
    original_size = src.stat().st_size
    tmp = out.with_suffix(".tmp.pdf")
    try:
        pdf = pikepdf.open(str(src), password=password) if password else pikepdf.open(str(src))
    except pikepdf.PasswordError:
        raise PdfError("document requires a password to optimize")
    except Exception as exc:
        pdf = None
        raise PdfError(f"could not open PDF: {exc}")
    images_opt = 0
    if level in ("medium", "high") and password == "":
        # image pass works on an unencrypted file
        doc = pymupdf.open(str(src))
        if not doc.needs_pass:
            quality = 55 if level == "medium" else 35
            scale = 0.85 if level == "medium" else 0.65
            try:
                images_opt = _recompress_images(doc, quality, scale)
                if images_opt:
                    doc.save(str(tmp), garbage=3, deflate=True)
                    doc.close()
                    pdf.close()
                    pdf = pikepdf.open(str(tmp))
            except Exception:
                pass
        doc.close()
    save_kw = dict(compress_streams=True)
    if level in ("medium", "high"):
        save_kw["object_stream_mode"] = pikepdf.ObjectStreamMode.generate
    if level == "high":
        save_kw["recompress_flate"] = True
    if strip_metadata:
        # pikepdf 10 has no remove_metadata kw: drop Info + XMP before saving
        try:
            pdf.docinfo.clear()
        except Exception:
            pass
        if "/Metadata" in pdf.Root:
            del pdf.Root["/Metadata"]
    pdf.save(str(out), **save_kw)
    pdf.close()
    if tmp.exists():
        tmp.unlink(missing_ok=True)
    new_size = out.stat().st_size
    saved = round(max(0.0, (1 - new_size / original_size) * 100), 2)
    return {"original_size": original_size, "new_size": new_size,
            "percent_saved": saved, "images_optimized": images_opt}


def repair_pdf(src: Path, out: Path) -> dict:
    """Attempt repair of a damaged PDF via pikepdf recovery then PyMuPDF fallback."""
    try:
        pdf = pikepdf.open(str(src), check=pikepdf.RepairMode.FULL_REPAIR,
                          allow_if_invalid=True)
        pdf.save(str(out))
        pdf.close()
        return {"repaired": True, "engine": "pikepdf"}
    except Exception as exc:
        first = f"pikepdf: {exc}"
    try:
        doc = pymupdf.open(str(src))
        doc.save(str(out), garbage=3, deflate=True)
        doc.close()
        return {"repaired": True, "engine": "pymupdf"}
    except Exception as exc:
        raise PdfError(f"repair failed ({first}; pymupdf: {exc})")
