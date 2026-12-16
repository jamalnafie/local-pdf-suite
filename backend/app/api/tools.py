"""FastAPI routes wiring processors to HTTP. All paths localhost-only, ids only."""
from __future__ import annotations
import json, shutil, time, zipfile, io
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, Response

from ..utils.storage import (new_id, UPLOADS_DIR, OUTPUTS_DIR, DB_PATH, ensure_dirs,
                             register_history, cleanup_older_than, MAX_UPLOAD_BYTES)
from ..utils.security import detect_kind, allowed_for
from ..utils import progress as prog
from ..services.registry import (add_upload, add_output, get as reg_get,
                                 list_files as reg_list)
from ..processors import organized, optimize, edit, security_tools, convert_to_pdf, convert_from_pdf, advanced
from ..processors.common import PdfError, render_png, pages_of

router = APIRouter()

TASKS: dict[str, dict] = {}  # task_id -> {files: {file_id: {...}}, created}


def _task(task_id: str | None) -> str:
    if task_id and task_id in TASKS:
        return task_id
    tid = new_id("t")
    TASKS[tid] = {"files": {}, "created": time.time()}
    return tid


def _file_or_404(file_id: str):
    rec = reg_get(file_id)
    if not rec or not Path(rec["path"]).exists():
        raise HTTPException(400, f"unknown or expired file id {file_id}")
    return rec


def _out_path() -> Path:
    OUTSESSION = OUTPUTS_DIR / new_id("o")
    OUTSESSION.mkdir(parents=True, exist_ok=True)
    return OUTSESSION


def _register_out(task_id: str, path: Path, name: str) -> dict:
    out_id = new_id("f")
    add_output(task_id, out_id, name, path)
    return {"out_id": out_id, "name": name, "size": path.stat().st_size}


def _run(task_id: str, tool: str, fn, *args, bytes_in=0, **kw):
    """Run a processor with timing + history. Returns (result, job) with job id."""
    t0 = time.time()
    res = fn(*args, **kw)
    dur = time.time() - t0
    return res, t0, dur


class ToolError(Exception):
    pass


def _safe(fn):
    """Decorator: translate PdfError to 400 JSON with message; record history."""
    import functools

    @functools.wraps(fn)
    def wrapper(*args, **kw):
        t0 = time.time()
        fsv = kw.get("files")
        nfiles = len([x for x in str(fsv).split(",") if x]) if fsv else (1 if "file" in kw else 0)
        tid = str(kw.get("task_id") or "")

        def hist(status: str, res=None):
            out_bytes = 0
            if isinstance(res, dict) and isinstance(res.get("outputs"), list):
                out_bytes = sum(int(o.get("size", 0)) for o in res["outputs"])
            register_history(DB_PATH, fn.__name__, tid, status, nfiles, 0, out_bytes, time.time() - t0)

        try:
            res = fn(*args, **kw)
            hist("ok", res)
            return res
        except PdfError as e:
            hist("error")
            raise HTTPException(400, str(e))
        except HTTPException:
            raise
        except Exception as e:
            hist("error")
            raise HTTPException(500, f"processing error: {type(e).__name__}: {e}")
    return wrapper


# ---------------- upload ----------------

@router.post("/upload")
def upload(task_id: str | None = Form(None),
           files: list[UploadFile] = File(...),
           tool: str = Form("organize")):
    tid = _task(task_id)
    task = TASKS[tid]
    added = []
    for uf in files:
        data = uf.file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"{uf.filename}: exceeds size limit")
        kind = detect_kind(uf.filename, data)
        if kind is None:
            raise HTTPException(400, f"{uf.filename}: unsupported or corrupted file")
        file_id = new_id("f")
        d = UPLOADS_DIR / tid
        d.mkdir(parents=True, exist_ok=True)
        path = d / f"{file_id}.bin"
        path.write_bytes(data)
        add_upload(tid, file_id, uf.filename, path, kind)
        task["files"][file_id] = {"name": uf.filename, "kind": kind}
        added.append({"file_id": file_id, "name": uf.filename,
                      "size": len(data), "kind": kind})
    return {"task_id": tid, "files": added}


# ---------------- previews / downloads ----------------

@router.get("/thumb")
def thumb(file_id: str = Query(...), page: int = 0, dpi: int = 100,
          password: str = ""):
    rec = _file_or_404(file_id)
    try:
        png = render_png(Path(rec["path"]), page, dpi, password)
    except PdfError as e:
        raise HTTPException(400, str(e))
    return Response(png, media_type="image/png")


@router.get("/download/{out_id}")
def download(out_id: str, name: str = Query("result.bin")):
    rec = reg_get(out_id)
    if not rec:
        raise HTTPException(404, "output not found (expired session?)")
    p = Path(rec["path"])
    if not p.exists():
        raise HTTPException(404, "output file cleaned up")
    return FileResponse(str(p), filename=safe_nm(name or rec["name"]))


def safe_nm(s: str) -> str:
    import os
    return os.path.basename(s) or "result.bin"


@router.get("/zip")
def make_zip(ids: str = Query(..., description="comma-separated out ids")):
    buf = io.BytesIO()
    names: set[str] = set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for fid in ids.split(","):
            rec = reg_get(fid.strip())
            if not rec:
                continue
            p = Path(rec["path"])
            if not p.exists():
                continue
            nm = rec["name"]
            c = 1
            while nm in names:
                c += 1
                nm = f"{Path(rec['name']).stem}_{c}{Path(rec['name']).suffix}"
            names.add(nm)
            zf.write(str(p), nm)
    buf.seek(0)
    return Response(buf.read(), media_type="application/zip")


@router.get("/progress/{job_id}")
def progress(job_id: str):
    e = prog.get(job_id)
    if not e:
        raise HTTPException(404, "job ended/expired")
    return e


# ---------------- tool endpoints ----------------

def _pdf_file(file_id: str, password_hint: str = ""):
    rec = _file_or_404(file_id)
    if rec["kind"] != "pdf":
        raise HTTPException(400, "selected file is not a PDF")
    return Path(rec["path"])


@router.post("/merge")
@_safe
def merge(task_id: str = Form(...), files: str = Form(...)):
    ids = [f.strip() for f in files.split(",")]
    out = _out_path() / "merged.pdf"
    srcs = [_pdf_file(i) for i in ids]
    n = organized.merge(srcs, out)
    return {"job": prog.create(), "pages": n,
            "outputs": [_register_out(task_id, out, "merged.pdf")]}


@router.post("/split")
@_safe
def split(task_id: str = Form(...), file: str = Form(...),
          mode: str = Form("ranges"), ranges: str = Form(""), password: str = Form("")):
    src = _pdf_file(file)
    out_dir = _out_path()
    rg = [r for r in ranges.split(";") if r.strip()]
    paths = organized.split_pdf(src, out_dir, mode, rg, password)
    outputs = [_register_out(task_id, p, p.name) for p in paths]
    return {"outputs": outputs, "count": len(outputs)}


@router.post("/extract")
@_safe
def extract(task_id: str = Form(...), file: str = Form(...),
            pages: str = Form(...), password: str = Form("")):
    src = _pdf_file(file)
    out = _out_path() / "extracted.pdf"
    n = organized.extract_pages(src, out, organized.parse_page_range(pages, pages_of(src)), password)
    return {"pages": n, "outputs": [_register_out(task_id, out, "extracted.pdf")]}


@router.post("/remove")
@_safe
def remove(task_id: str = Form(...), file: str = Form(...), pages: str = Form(...)):
    src = _pdf_file(file)
    out = _out_path() / "removed.pdf"
    n = organized.remove_pages(src, out, organized.parse_page_range(pages, pages_of(src)))
    return {"pages": n, "outputs": [_register_out(task_id, out, "removed.pdf")]}


@router.post("/reverse")
@_safe
def reverse(task_id: str = Form(...), file: str = Form(...)):
    src = _pdf_file(file)
    out = _out_path() / "reversed.pdf"
    n = organized.reverse_pages(src, out)
    return {"pages": n, "outputs": [_register_out(task_id, out, "reversed.pdf")]}


@router.post("/duplicate")
@_safe
def duplicate(task_id: str = Form(...), file: str = Form(...),
              page: int = Form(0), times: int = Form(1)):
    src = _pdf_file(file)
    out = _out_path() / "duplicated.pdf"
    n = organized.duplicate_page(src, out, page, times)
    return {"pages": n, "outputs": [_register_out(task_id, out, "duplicated.pdf")]}


@router.post("/rotate")
@_safe
def rotate(task_id: str = Form(...), file: str = Form(...), pages: str = Form(...),
           delta: int = Form(90)):
    src = _pdf_file(file)
    out = _out_path() / "rotated.pdf"
    n = organized.rotate_pages(src, out, organized.parse_page_range(pages, pages_of(src)), delta)
    return {"pages": n, "outputs": [_register_out(task_id, out, "rotated.pdf")]}


@router.post("/workspace-apply")
@_safe
def workspace_apply(task_id: str = Form(...), file: str = Form(...),
                    spec: str = Form(...)):
    src = _pdf_file(file)
    pages = json.loads(spec)
    out = _out_path() / "organized.pdf"
    n = organized.apply_workspace_page_order(src, out, pages)
    return {"pages": n, "outputs": [_register_out(task_id, out, "organized.pdf")]}


@router.post("/organize-multi")
@_safe
def organize_multi(task_id: str = Form(...), sources: str = Form(...)):
    data = json.loads(sources)  # [{"file":id,"pages":[{page,rotation}]}]
    pairs = [(_pdf_file(d["file"]), d["pages"]) for d in data]
    out = _out_path() / "combined.pdf"
    n = organized.organize_multi(pairs, out)
    return {"pages": n, "outputs": [_register_out(task_id, out, "combined.pdf")]}


@router.post("/optimize")
@_safe
def optimize_ep(task_id: str = Form(...), file: str = Form(...),
                level: str = Form("medium"), strip_metadata: bool = Form(False)):
    src = _pdf_file(file)
    out = _out_path() / "optimized.pdf"
    meta = optimize.optimize_pdf(src, out, level, strip_metadata)
    return {"outputs": [_register_out(task_id, out, "optimized.pdf")], "report": meta}


@router.post("/repair")
@_safe
def repair_ep(task_id: str = Form(...), file: str = Form(...)):
    src = _pdf_file(file)
    out = _out_path() / "repaired.pdf"
    meta = optimize.repair_pdf(src, out)
    return {"outputs": [_register_out(task_id, out, "repaired.pdf")], "report": meta}


@router.post("/to-pdf")
@_safe
def to_pdf(task_id: str = Form(...), files: str = Form(...),
           page_size: str = Form("a4"), orientation: str = Form("auto"),
           margin_px: float = Form(0), fit: str = Form("contain")):
    """Images only (jpg/png/webp/tiff) -> one PDF. Office docs use /office-to-pdf."""
    ids = [f.strip() for f in files.split(",")]
    recs = []
    for i in ids:
        rec = _file_or_404(i)
        if rec["kind"] not in ("jpg", "png", "webp", "tiff"):
            raise HTTPException(400, f"{rec['name']}: not an image — use /office-to-pdf")
        recs.append(Path(rec["path"]))
    out = _out_path() / "images.pdf"
    n = convert_to_pdf.images_to_pdf(recs, out, page_size, orientation, margin_px, fit)
    return {"pages": n, "outputs": [_register_out(task_id, out, "images.pdf")]}


@router.post("/office-to-pdf")
@_safe
def office_to_pdf(task_id: str = Form(...), file: str = Form(...)):
    rec = _file_or_404(file)
    if rec["kind"] not in ("docx", "xlsx", "pptx", "txt", "html"):
        raise HTTPException(400, "not a convertible document")
    p = Path(rec["path"])
    out = _out_path() / "converted.pdf"
    if rec["kind"] == "docx":
        convert_to_pdf.docx_to_pdf(p, out)
    elif rec["kind"] == "xlsx":
        convert_to_pdf.xlsx_to_pdf(p, out)
    elif rec["kind"] == "pptx":
        convert_to_pdf.pptx_to_pdf(p, out)
    elif rec["kind"] == "txt":
        convert_to_pdf.txt_to_pdf(p.read_text("utf-8", "ignore"), out)
    else:
        convert_to_pdf.html_to_pdf(p, out)
    return {"outputs": [_register_out(task_id, out, "converted.pdf")]}


@router.post("/from-pdf")
@_safe
def from_pdf(task_id: str = Form(...), file: str = Form(...),
             mode: str = Form("images"), fmt: str = Form("jpg"), dpi: int = Form(150)):
    src = _pdf_file(file)
    if mode == "images":
        out_dir = _out_path()
        paths = convert_from_pdf.pdf_to_images(src, out_dir, fmt, dpi)
        return {"outputs": [_register_out(task_id, p, p.name) for p in paths]}
    if mode == "extract_images":
        out_dir = _out_path()
        paths = convert_from_pdf.extract_images(src, out_dir)
        return {"outputs": [_register_out(task_id, p, p.name) for p in paths]}
    if mode == "txt":
        out = _out_path() / "text.txt"
        convert_from_pdf.pdf_to_txt(src, out)
        return {"outputs": [_register_out(task_id, out, "text.txt")]}
    if mode == "docx":
        out = _out_path() / "converted.docx"
        convert_from_pdf.pdf_to_docx(src, out)
        return {"outputs": [_register_out(task_id, out, "converted.docx")]}
    if mode == "xlsx":
        out = _out_path() / "tables.xlsx"
        n = convert_from_pdf.pdf_to_xlsx(src, out)
        return {"tables": n, "outputs": [_register_out(task_id, out, "tables.xlsx")]}
    if mode == "pptx":
        out = _out_path() / "slides.pptx"
        n = convert_from_pdf.pdf_to_pptx(src, out)
        return {"slides": n, "outputs": [_register_out(task_id, out, "slides.pptx")]}
    raise HTTPException(400, "unknown mode")


# ---- edit ----

@router.post("/edit/text")
@_safe
def edit_text_ep(task_id: str = Form(...), file: str = Form(...), items: str = Form(...)):
    src = _pdf_file(file)
    out = _out_path() / "edited.pdf"
    edit.add_text(src, out, json.loads(items))
    return {"outputs": [_register_out(task_id, out, "edited.pdf")]}


@router.post("/edit/image")
@_safe
def edit_image_ep(task_id: str = Form(...), file: str = Form(...), items: str = Form(...)):
    src = _pdf_file(file)
    out = _out_path() / "edited.pdf"
    edit.add_image(src, out, json.loads(items))
    return {"outputs": [_register_out(task_id, out, "edited.pdf")]}


@router.post("/edit/shapes")
@_safe
def edit_shapes_ep(task_id: str = Form(...), file: str = Form(...), items: str = Form(...)):
    src = _pdf_file(file)
    out = _out_path() / "edited.pdf"
    edit.add_shapes(src, out, json.loads(items))
    return {"outputs": [_register_out(task_id, out, "edited.pdf")]}


@router.post("/edit/annotations")
@_safe
def edit_ann_ep(task_id: str = Form(...), file: str = Form(...), items: str = Form(...)):
    src = _pdf_file(file)
    out = _out_path() / "annotated.pdf"
    edit.add_annotations(src, out, json.loads(items))
    return {"outputs": [_register_out(task_id, out, "annotated.pdf")]}


@router.post("/edit/signature")
@_safe
def edit_sig_ep(task_id: str = Form(...), file: str = Form(...), items: str = Form(...)):
    src = _pdf_file(file)
    out = _out_path() / "signed.pdf"
    edit.add_signature(src, out, json.loads(items))
    return {"outputs": [_register_out(task_id, out, "signed.pdf")],
            "note": "visual signature only — not a certified digital signature"}


@router.post("/edit/page-numbers")
@_safe
def edit_pn_ep(task_id: str = Form(...), file: str = Form(...), position: str = Form("bottom-center"),
               start: int = Form(1), format: str = Form("{n} / {total}")):
    src = _pdf_file(file)
    out = _out_path() / "numbered.pdf"
    edit.add_page_numbers(src, out, position=position, start=start, format=format)
    return {"outputs": [_register_out(task_id, out, "numbered.pdf")]}


@router.post("/edit/watermark")
@_safe
def edit_wm_ep(task_id: str = Form(...), file: str = Form(...), text: str = Form(""),
               image_b64: str = Form(""), opacity: float = Form(0.3),
               position: str = Form("center"), rotation: float = Form(45.0),
               font_size_px: float = Form(48), pages: str = Form("all"),
               tile: bool = Form(False)):
    src = _pdf_file(file)
    out = _out_path() / "watermarked.pdf"
    edit.add_watermark(src, out, text=text, image_b64=image_b64, opacity=opacity,
                       position=position, rotation=rotation,
                       font_size_px=font_size_px, pages=pages, tile=tile)
    return {"outputs": [_register_out(task_id, out, "watermarked.pdf")]}


@router.post("/edit/redact")
@_safe
def edit_redact_ep(task_id: str = Form(...), file: str = Form(...), items: str = Form(...)):
    src = _pdf_file(file)
    out = _out_path() / "redacted.pdf"
    rep = edit.redact(src, out, json.loads(items))
    return {"report": rep, "outputs": [_register_out(task_id, out, "redacted.pdf")]}


@router.post("/edit/metadata")
@_safe
def edit_md_ep(task_id: str = Form(...), file: str = Form(...), fields: str = Form(...)):
    src = _pdf_file(file)
    out = _out_path() / "metadata-edited.pdf"
    rep = edit.edit_metadata(src, out, json.loads(fields))
    return {"report": rep, "outputs": [_register_out(task_id, out, "metadata-edited.pdf")]}


@router.get("/metadata")
@_safe
def metadata_ep(file: str = Query(...)):
    src = _pdf_file(file)
    return advanced.extract_metadata(src)


# ---- security ----

@router.post("/protect")
@_safe
def protect_ep(task_id: str = Form(...), file: str = Form(...),
               password: str = Form(...), owner_password: str = Form(""),
               permissions: str = Form("")):
    src = _pdf_file(file)
    out = _out_path() / "protected.pdf"
    perms = json.loads(permissions) if permissions else None
    rep = security_tools.protect_pdf(src, out, password, owner_password or None, perms)
    return {"report": rep, "outputs": [_register_out(task_id, out, "protected.pdf")]}


@router.post("/unlock")
@_safe
def unlock_ep(task_id: str = Form(...), file: str = Form(...), password: str = Form(...)):
    src = _pdf_file(file)
    out = _out_path() / "unlocked.pdf"
    rep = security_tools.unlock_pdf(src, out, password)
    return {"report": rep, "outputs": [_register_out(task_id, out, "unlocked.pdf")]}


# ---- advanced ----

@router.post("/ocr")
@_safe
def ocr_ep(task_id: str = Form(...), file: str = Form(...), langs: str = Form("eng"),
           dpi: int = Form(300), max_pages: int = Form(20)):
    src = _pdf_file(file)
    jid = prog.create()
    try:
        txt = advanced.ocr_text(src, langs, dpi, max_pages, jid)
    finally:
        prog.finish(jid)
    out = _out_path() / "ocr.txt"
    out.write_text(txt, "utf-8")
    return {"text": txt, "outputs": [_register_out(task_id, out, "ocr.txt")]}


@router.post("/searchable")
@_safe
def searchable_ep(task_id: str = Form(...), file: str = Form(...), langs: str = Form("eng"),
                  dpi: int = Form(200)):
    src = _pdf_file(file)
    out = _out_path() / "searchable.pdf"
    jid = prog.create()
    try:
        rep = advanced.searchable_pdf(src, out, langs, dpi, job=jid)
    finally:
        prog.finish(jid)
    return {"report": rep, "outputs": [_register_out(task_id, out, "searchable.pdf")]}


@router.post("/compare")
@_safe
def compare_ep(a: str = Form(...), b: str = Form(...)):
    rep = advanced.compare_pdfs(_pdf_file(a), _pdf_file(b))
    return {"report": rep}


@router.post("/crop")
@_safe
def crop_ep(task_id: str = Form(...), file: str = Form(...),
            crop: str = Form('{"left":5,"top":5,"right":5,"bottom":5}'),
            page: int = Form(-1)):
    src = _pdf_file(file)
    out = _out_path() / "cropped.pdf"
    advanced.crop_pdf(src, out, json.loads(crop), None if page < 0 else page)
    return {"outputs": [_register_out(task_id, out, "cropped.pdf")]}


@router.post("/pdfa")
@_safe
def pdfa_ep(task_id: str = Form(...), file: str = Form(...)):
    src = _pdf_file(file)
    out = _out_path() / "pdfa.pdf"
    rep = advanced.pdfa_conversion(src, out)
    return {"report": rep, "outputs": [_register_out(task_id, out, "pdfa.pdf")]}


# ---- housekeeping ----

@router.get("/history")
def history():
    from ..utils.storage import read_history
    return {"history": read_history(100)}


@router.post("/cleanup")
def cleanup(older_than_seconds: float = Form(86400)):
    return {"removed_sessions": cleanup_older_than(older_than_seconds)}


@router.get("/health")
def health():
    return {"ok": True, "engine": "pageforge", "processing": "local-only"}
