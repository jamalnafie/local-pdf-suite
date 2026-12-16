"""Advanced: OCR (Tesseract), searchable PDF, PDF/A best-effort, compare, crop, metadata."""
from __future__ import annotations
import difflib, os, subprocess, shutil
from pathlib import Path
import pymupdf
from .common import PdfError, open_pdf

TESS = Path(__file__).resolve().parents[2] / "third_party" / "tesseract" / "tesseract.exe"
TESSDATA = Path(__file__).resolve().parents[2] / "third_party" / "tesseract" / "tessdata"


def tesseract_available() -> bool:
    if TESS.exists():
        return True
    return shutil.which("tesseract") is not None


def _tesseract_cmd() -> list[str]:
    if TESS.exists():
        return [str(TESS)]
    return ["tesseract"]


def ocr_text(src: Path, langs: str = "eng", dpi: int = 300,
             max_pages: int = 100, job: str | None = None) -> str:
    """OCR each page image with Tesseract. Requires local tesseract binary."""
    import pytesseract
    from PIL import Image
    from ..utils import progress as _p
    if not tesseract_available():
        raise PdfError("Tesseract not installed (run scripts/setup_tesseract.ps1)")
    old = os.environ.get("TESSDATA_PREFIX")
    if TESSDATA.exists():
        os.environ["TESSDATA_PREFIX"] = str(TESSDATA)
    pytesseract.pytesseract.tesseract_cmd = _tesseract_cmd()[0]
    doc = open_pdf(src)
    n = min(doc.page_count, max_pages)
    chunks = []
    for i in range(n):
        pix = doc[i].get_pixmap(dpi=dpi, alpha=False)
        im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        txt = pytesseract.image_to_string(im, lang=langs)
        chunks.append(txt)
        _p.set_progress(job, f"OCR page {i + 1}/{n}", (i + 1) / n * 90)
    doc.close()
    if old is not None:
        os.environ["TESSDATA_PREFIX"] = old
    return "\n\n".join(chunks)


def searchable_pdf(src: Path, out: Path, langs: str = "eng", dpi: int = 300,
                   max_pages: int = 50, job: str | None = None) -> dict:
    """OCR and overlay invisible text so the PDF becomes searchable/selectable."""
    import pytesseract
    from PIL import Image
    from ..utils import progress as _p
    if not tesseract_available():
        raise PdfError("Tesseract not installed (run scripts/setup_tesseract.ps1)")
    pytesseract.pytesseract.tesseract_cmd = _tesseract_cmd()[0]
    if TESSDATA.exists():
        os.environ["TESSDATA_PREFIX"] = str(TESSDATA)
    doc = open_pdf(src)
    n = min(doc.page_count, max_pages)
    words_total = 0
    for i in range(n):
        page = doc[i]
        zoom = dpi / 72.0
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        data = pytesseract.image_to_data(im, lang=langs,
                                         output_type=pytesseract.Output.DICT)
        count = len(data["text"])
        for w in range(count):
            txt = (data["text"][w] or "").strip()
            if not txt:
                continue
            x = data["left"][w] / zoom
            y = data["top"][w] / zoom
            bw = data["width"][w] / zoom
            h = data["height"][w] / zoom
            fs = max(4.0, h * 0.75)
            page.insert_text((x, y + h * 0.8), txt, fontsize=fs,
                             render_mode=3,  # invisible
                             )
            words_total += 1
        _p.set_progress(job, f"OCR page {i + 1}/{n}", (i + 1) / n * 90)
    save_ok = True
    doc.save(str(out), garbage=3, deflate=True)
    doc.close()
    return {"pages": n, "ocr_words": words_total}


def crop_pdf(src: Path, out: Path, crop_pct: dict, page: int | None = None) -> int:
    """crop_pct: {left,top,right,bottom} percentages 0-100."""
    doc = open_pdf(src)
    pages = [page] if page is not None else list(range(doc.page_count))
    for i in pages:
        p = doc[i]
        r = p.rect
        l = r.width * float(crop_pct.get("left", 0)) / 100
        t = r.height * float(crop_pct.get("top", 0)) / 100
        rr = r.width * float(crop_pct.get("right", 0)) / 100
        b = r.height * float(crop_pct.get("bottom", 0)) / 100
        new = pymupdf.Rect(r.x0 + l, r.y0 + t, r.x1 - rr, r.y1 - b)
        if new.is_empty or new.width < 10 or new.height < 10:
            doc.close()
            raise PdfError("crop would leave an empty page")
        p.set_cropbox(new)
    n = len(pages)
    doc.save(str(out), garbage=3, deflate=True)
    doc.close()
    return n


def compare_pdfs(a: Path, b: Path, job: str | None = None) -> dict:
    """Text diff + per-page visual difference ratio (rendered at 100 dpi)."""
    from PIL import Image, ImageChops
    from ..utils import progress as _p
    da, db = open_pdf(a), open_pdf(b)
    ta = [da[i].get_text("text") for i in range(da.page_count)]
    tb = [db[i].get_text("text") for i in range(db.page_count)]
    n = max(da.page_count, db.page_count)
    pages = []
    identical = True
    for i in range(n):
        pa = ta[i] if i < len(ta) else ""
        pb = tb[i] if i < len(tb) else ""
        words_a = pa.split()
        words_b = pb.split()
        sm = difflib.SequenceMatcher(None, words_a, words_b)
        changed = sum(max(s[2] - s[1], s[4] - s[3]) for s in sm.get_opcodes()
                      if s[0] != "equal")
        text_changed = round(changed / max(1, max(len(words_a), len(words_b))) * 100, 1)
        if pa != pb:
            identical = False
        visual = None
        if i < da.page_count and i < db.page_count:
            pixa = da[i].get_pixmap(dpi=100, alpha=False)
            pixb = db[i].get_pixmap(dpi=100, alpha=False)
            ia = Image.frombytes("RGB", (pixa.width, pixa.height), pixa.samples)
            ib = Image.frombytes("RGB", (pixb.width, pixb.height), pixb.samples)
            if ia.size != ib.size:
                visual = 100.0
            else:
                diff = ImageChops.difference(ia, ib)
                hist = diff.convert("L").histogram()
                changed = sum(hist[8:])
                visual = round(changed / (ia.width * ia.height) * 100, 2)
        pages.append({"page": i + 1, "text_changed_percent": text_changed,
                      "visual_changed_percent": visual,
                      "text_a_excerpt": pa[:300], "text_b_excerpt": pb[:300]})
        _p.set_progress(job, f"compare page {i + 1}/{n}", (i + 1) / n * 90)
    result = {"page_count_a": len(ta), "page_count_b": len(tb),
              "identical_text": identical, "pages": pages}
    da.close(); db.close()
    return result


def extract_metadata(src: Path) -> dict:
    doc = open_pdf(src)
    return {"metadata": doc.metadata, "pages": doc.page_count,
            "page_sizes": [[round(p.rect.width, 1), round(p.rect.height, 1)]
                           for p in doc][:10]}


def pdfa_conversion(src: Path, out: Path) -> dict:
    """Best-effort PDF/A-1b tagging: XMP identification, sRGB output intent,
    metadata, PDF version bump. Full validation needs a conformer; we document limits."""
    import pikepdf
    from pikepdf import Pdf, Array, Dictionary, Name
    from pikepdf.models.metadata import PdfMetadata
    pdf = Pdf.open(str(src))
    PdfMetadata.register_xml_namespace("http://www.aiim.org/pdfa/ns/id/", "pdfaid")
    with pdf.open_metadata(set_pikepdf_as_editor=False) as meta:
        meta["pdfaid:part"] = "1"
        meta["pdfaid:conformance"] = "B"
    # output intent with sRGB ICC profile
    icc = _srgb_icc()
    if icc:
        stream = pdf.make_stream(icc)
        stream["/N"] = 3
        stream["/Range"] = Array([0.0, 1.0, 0.0, 1.0, 0.0, 1.0])
        stream["/Alternate"] = Name("/DeviceRGB")
        obj = Dictionary(
            Type=Name.OutputIntent,
            S=Name("/GTSRGB IEC61966.2.1"),
            OutputIntentCondition="sRGB IEC61966.2.1",
            OutputIntentConditionIdentifier=Name("/sRGB"),
            Info=pdf.make_stream(b"pageforge srgb"),
            DestOutputReference=stream,
        )
        pdf.Root["/OutputIntents"] = Array([obj])
    pdf.save(str(out), linearize=False, min_version="1.4")
    pdf.close()
    return {"tagged": "PDF/A-1b (best-effort; verify with a conformer)",
            "output_intent": bool(icc), "xmp_pdfaid_part": 1}


def _srgb_icc() -> bytes:
    p = Path(__file__).resolve().parents[2] / "third_party" / "srgb.icc"
    if p.exists():
        return p.read_bytes()
    try:
        from PIL import ImageCms
        prof = ImageCms.createProfile("sRGB")
        return ImageCms.ImageCmsProfile(prof).tobytes()
    except Exception:
        return b""
