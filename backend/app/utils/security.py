"""Validation + magic-byte security checks for uploads."""
from __future__ import annotations
import zipfile, io, os

MAGIC = {
    "pdf": b"%PDF",
    "zip": b"PK",            # docx/xlsx/pptx are zips
    "jpeg": b"\xff\xd8",
    "png": b"\x89PNG",
    "webp_head6": b"RIFF",   # webp: RIFF....WEBP
    "tiff_le": b"II*",
    "tiff_be": b"MM*",
    "txt": None,
    "html": None,
}


def detect_kind(filename: str, data: bytes) -> str | None:
    """Return one of pdf|docx|xlsx|pptx|jpg|png|webp|tiff|txt|html or None."""
    head = data[:12]
    ext = os.path.splitext(filename)[1].lower()
    if head.startswith(MAGIC["pdf"]):
        return "pdf"
    if head.startswith(MAGIC["zip"]):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                names = set(zf.namelist())
                if "word/document.xml" in names:
                    return "docx"
                if "xl/workbook.xml" in names:
                    return "xlsx"
                if "ppt/presentation.xml" in names:
                    return "pptx"
        except Exception:
            return None
    if head.startswith(MAGIC["jpeg"]) and ext in (".jpg", ".jpeg"):
        return "jpg"
    if head.startswith(MAGIC["png"]):
        return "png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head[:3] in (b"II*", b"MM*"):
        return "tiff"
    if ext in (".txt", ".md") and (b"\x00" not in head):
        return "txt"
    if ext in (".html", ".htm"):
        try:
            data.decode("utf-8", "ignore")[:200000]
            return "html"
        except Exception:
            return None
    return None


IMAGE_KINDS = {"jpg", "png", "webp", "tiff"}
DOC_KINDS = {"docx", "xlsx", "pptx", "txt", "html"}


def allowed_for(tool: str, kind: str | None) -> bool:
    if kind is None:
        return False
    if tool in ("organize", "optimize", "edit", "security", "advanced"):
        return kind == "pdf"
    if tool == "convert_to_pdf":
        return kind in IMAGE_KINDS | DOC_KINDS
    if tool == "convert_from_pdf":
        return kind == "pdf"
    return False
