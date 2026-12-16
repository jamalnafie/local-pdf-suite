"""Organize: merge, split, extract, remove, reorder, rotate, duplicate, reverse."""
from __future__ import annotations
from pathlib import Path
from .common import open_pdf, save_pdf, PdfError


def parse_page_range(spec: str, page_count: int) -> list[int]:
    """'1-3,5' -> [0,1,2,4]. Raises PdfError on bad input."""
    out: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            try:
                a_i, b_i = int(a), int(b)
            except ValueError:
                raise PdfError(f"invalid range: {part}")
            if a_i < 1 or b_i > page_count or a_i > b_i:
                raise PdfError(f"range out of bounds: {part}")
            out.extend(range(a_i - 1, b_i))
        else:
            try:
                i = int(part)
            except ValueError:
                raise PdfError(f"invalid page: {part}")
            if i < 1 or i > page_count:
                raise PdfError(f"page out of bounds: {part}")
            out.append(i - 1)
    return out


def merge(paths: list[Path], out: Path, password: str = "") -> int:
    merged = pymupdf_doc = __import__("pymupdf").open()
    count = 0
    for p in paths:
        src = open_pdf(p, password)
        merged.insert_pdf(src)
        count += src.page_count
        src.close()
    save_pdf(merged, out)
    merged.close()
    return count


def extract_pages(path: Path, out: Path, pages: list[int], password: str = "") -> int:
    doc = open_pdf(path, password)
    new = __import__("pymupdf").open()
    new.insert_pdf(doc, from_page=pages[0], to_page=pages[-1]) if pages == list(range(pages[0], pages[-1] + 1)) else None
    if not new.page_count:
        for p in pages:
            new.insert_pdf(doc, from_page=p, to_page=p)
    save_pdf(new, out)
    new.close(); doc.close()
    return new.page_count if False else len(pages)


def remove_pages(path: Path, out: Path, remove: list[int], password: str = "") -> int:
    doc = open_pdf(path, password)
    keep = [i for i in range(doc.page_count) if i not in set(remove)]
    return extract_pages_from_doc(doc, out, keep)


def reverse_pages(path: Path, out: Path, password: str = "") -> int:
    doc = open_pdf(path, password)
    return extract_pages_from_doc(doc, out, list(range(doc.page_count - 1, -1, -1)))


def duplicate_page(path: Path, out: Path, page: int, times: int = 1, password: str = "") -> int:
    doc = open_pdf(path, password)
    spec = []
    for i in range(doc.page_count):
        spec.append(i)
        if i == page:
            spec.extend([i] * times)
    return extract_pages_from_doc(doc, out, spec)


def rotate_pages(path: Path, out: Path, pages: list[int], delta: int, password: str = "") -> int:
    doc = open_pdf(path, password)
    for p in pages:
        page = doc[p]
        page.set_rotation((page.rotation + delta) % 360)
    n = doc.page_count
    save_pdf(doc, out)
    doc.close()
    return n


def split_pdf(path: Path, out_dir: Path, mode: str = "ranges",
              ranges: list[str] | None = None, password: str = "") -> list[Path]:
    doc = open_pdf(path, password)
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs: list[Path] = []
    if mode == "individual":
        groups = [[i] for i in range(doc.page_count)]
    elif mode == "ranges" and ranges:
        groups = [parse_page_range(r, doc.page_count) for r in ranges]
    else:
        raise PdfError("split mode must be 'ranges' or 'individual'")
    for n, g in enumerate(groups, start=1):
        new = __import__("pymupdf").open()
        for p in g:
            new.insert_pdf(doc, from_page=p, to_page=p)
        op = out_dir / f"split_{n:03d}.pdf"
        save_pdf(new, op)
        new.close()
        outputs.append(op)
    doc.close()
    return outputs


def apply_workspace_page_order(path: Path, out: Path, pages: list[dict],
                               password: str = "") -> int:
    """pages: [{page: idx, rotation: delta}] in desired order (single source doc)."""
    doc = open_pdf(path, password)
    new = __import__("pymupdf").open()
    for spec in pages:
        i = int(spec["page"])
        new.insert_pdf(doc, from_page=i, to_page=i)
        npage = new[-1]
        if spec.get("rotation"):
            npage.set_rotation((doc[i].rotation + int(spec["rotation"])) % 360)
    save_pdf(new, out)
    new.close(); doc.close()
    return len(pages)


def organize_multi(sources: list[tuple[Path, list[dict]]], out: Path,
                   password: str = "") -> int:
    """Cross-document organize: list of (source, [{page, rotation}]) applied in order."""
    new = __import__("pymupdf").open()
    opened = []
    try:
        for path, specs in sources:
            doc = open_pdf(path, password)
            opened.append(doc)
            for spec in specs:
                i = int(spec["page"])
                new.insert_pdf(doc, from_page=i, to_page=i)
                npage = new[-1]
                if spec.get("rotation"):
                    npage.set_rotation((doc[i].rotation + int(spec["rotation"])) % 360)
        save_pdf(new, out)
        n = new.page_count
    finally:
        new.close()
        for d in opened:
            d.close()
    return n


import pymupdf  # noqa: E402 (used by helpers above via __import__)


def extract_pages_from_doc(doc, out: Path, page_spec: list[int]) -> int:
    new = pymupdf.open()
    for p in page_spec:
        new.insert_pdf(doc, from_page=p, to_page=p)
    save_pdf(new, out)
    n = new.page_count
    new.close()
    return n
