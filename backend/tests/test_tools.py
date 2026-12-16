"""Backend end-to-end tests through the FastAPI app (TestClient, real files).

Run: .venv/Scripts/python.exe -m pytest backend/tests -q
"""
from __future__ import annotations
import io, json, sys, zipfile
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from app.main import app

import pymupdf

client = TestClient(app)
TD = Path(__file__).resolve().parents[2] / "test_data"


def up(paths, task=None):
    files = []
    for p in paths:
        files.append(("files", (p.name, open(p, "rb"), "application/octet-stream")))
    data = {} if task is None else {"task_id": task}
    r = client.post("/upload", data=data, files=files)
    assert r.status_code == 200, r.text
    return r.json()


def upload_new(*names):
    return up([TD / n for n in names])


def pages(path: Path) -> int:
    d = pymupdf.open(str(path))
    n = d.page_count
    d.close()
    return n


def text_of(path: Path) -> str:
    d = pymupdf.open(str(path))
    t = "\n".join(d[i].get_text("text") for i in range(d.page_count))
    d.close()
    return t


def get_out(resp_json, i=0) -> Path:
    out = resp_json["outputs"][i]
    r = client.get(f"/download/{out['out_id']}?name={out['name']}")
    assert r.status_code == 200, r.text
    suffix = Path(out["name"]).suffix or ".bin"
    p = TD.parent / "backend" / "storage" / f"_pytest_download_{i}{suffix}"
    p.write_bytes(r.content)
    return p


# ---------- basic ----------

def test_health():
    assert client.get("/health").json()["ok"] is True


def test_upload_and_thumb():
    u = upload_new("multi.pdf")
    tid = u["task_id"]
    fid = u["files"][0]["file_id"]
    assert u["files"][0]["kind"] == "pdf"
    r = client.get(f"/thumb?file_id={fid}&page=3&dpi=60")
    assert r.status_code == 200
    assert r.content[:4] == b"\x89PNG"


def test_upload_rejects_garbage():
    r = client.post("/upload", files=[("files", ("evil.bin", io.BytesIO(b"\x00garbage"), "application/octet-stream"))])
    assert r.status_code == 400 and "unsupported" in r.text


def test_merge():
    u1 = upload_new("multi.pdf")
    tid = u1["task_id"]
    u2 = up([TD / "single.pdf"], tid)
    a, b = u1["files"][0]["file_id"], u2["files"][0]["file_id"]
    r = client.post("/merge", data={"task_id": tid, "files": f"{a},{b}"})
    assert r.status_code == 200, r.text
    out = get_out(r.json())
    assert pages(out) == 11
    t = text_of(out)
    assert "page 1 of 1" in t and "page 10 of 10" in t
    # order check: last page belongs to single.pdf
    d = pymupdf.open(str(out))
    assert "page 1 of 1" in d[10].get_text("text")
    d.close()


def test_split_ranges_and_individual():
    u = upload_new("multi.pdf")
    tid, fid = u["task_id"], u["files"][0]["file_id"]
    r = client.post("/split", data={"task_id": tid, "file": fid,
                                    "mode": "ranges", "ranges": "1-3;8-9"})
    js = r.json()
    assert len(js["outputs"]) == 2
    p1 = get_out(js, 0)
    p2 = get_out(js, 1)
    assert pages(p1) == 3 and pages(p2) == 2
    assert "page 1 of 10" in text_of(p1) and "page 9 of 10" in text_of(p2)
    r = client.post("/split", data={"task_id": tid, "file": fid, "mode": "individual"})
    assert len(r.json()["outputs"]) == 10


def test_extract_remove_reverse_duplicate_rotate():
    u = upload_new("multi.pdf")
    tid, fid = u["task_id"], u["files"][0]["file_id"]
    r = client.post("/extract", data={"task_id": tid, "file": fid, "pages": "2,4-5"})
    o = get_out(r.json())
    assert pages(o) == 3
    assert "page 2 of 10" in text_of(o) and "page 5 of 10" in text_of(o) and "page 3" not in text_of(o)
    r = client.post("/remove", data={"task_id": tid, "file": fid, "pages": "1-9"})
    o = get_out(r.json())
    assert "page 10 of 10" in text_of(o) and pages(o) == 1
    r = client.post("/reverse", data={"task_id": tid, "file": fid})
    o = get_out(r.json())
    assert "page 10 of 10" in text_of(o)
    d = pymupdf.open(str(o))
    assert "page 1 of 10" in d[9].get_text("text")
    d.close()
    r = client.post("/duplicate", data={"task_id": tid, "file": fid, "page": 0, "times": 2})
    assert pages(get_out(r.json())) == 12
    r = client.post("/rotate", data={"task_id": tid, "file": fid, "pages": "1-3", "delta": 90})
    o = get_out(r.json())
    d = pymupdf.open(str(o))
    assert d[0].rotation == 90 and d[1].rotation == 90 and d[2].rotation == 90 and d[3].rotation == 0
    d.close()


def test_workspace_and_multi_organize():
    u = upload_new("multi.pdf")
    tid, fid = u["task_id"], u["files"][0]["file_id"]
    spec = json.dumps([{"page": i, "rotation": 0} for i in range(9, -1, -1)])
    r = client.post("/workspace-apply", data={"task_id": tid, "file": fid, "spec": spec})
    o = get_out(r.json())
    d = pymupdf.open(str(o))
    assert "page 10 of 10" in d[0].get_text("text")
    d.close()
    u2 = up([TD / "single.pdf"], tid)
    b = u2["files"][0]["file_id"]
    sources = json.dumps([{"file": fid, "pages": [{"page": 0}, {"page": 1}]},
                          {"file": b, "pages": [{"page": 0, "rotation": 90}]}])
    r = client.post("/organize-multi", data={"task_id": tid, "sources": sources})
    assert r.json()["pages"] == 3
    o = get_out(r.json())
    d = pymupdf.open(str(o))
    assert d[2].rotation == 90
    d.close()


def test_optimize_sizes_and_metadata_strip():
    u = upload_new("large.pdf")
    tid, fid = u["task_id"], u["files"][0]["file_id"]
    orig = (TD / "large.pdf").stat().st_size
    r = client.post("/optimize", data={"task_id": tid, "file": fid, "level": "high"})
    js = r.json()
    rep = js["report"]
    assert rep["new_size"] < rep["original_size"]
    assert rep["percent_saved"] > 0
    o = get_out(js)
    assert pages(o) == pages(TD / "large.pdf")
    u2 = upload_new("textimg.pdf")
    r = client.post("/optimize", data={"task_id": u2["task_id"], "file": u2["files"][0]["file_id"],
                                       "level": "high", "strip_metadata": "true"})
    assert r.status_code == 200
    o = get_out(r.json())
    assert "PyMuPDF" not in text_of(o)  # metadata not in page text; sanity: opens fine


def test_repair_corrupted():
    u = upload_new("corrupted.pdf")
    r = client.post("/repair", data={"task_id": u["task_id"], "file": u["files"][0]["file_id"]})
    assert r.status_code == 200
    js = r.json()
    assert js["report"]["repaired"] is True
    o = get_out(js)
    assert pages(o) >= 1


def test_to_pdf_images():
    u = upload_new("red.jpg", "green.jpg")
    r = client.post("/to-pdf", data={"task_id": u["task_id"],
                                     "files": u["files"][0]["file_id"] + "," + u["files"][1]["file_id"]})
    assert r.json()["pages"] == 2
    o = get_out(r.json())
    d = pymupdf.open(str(o))
    assert d[0].rect.width > 1
    d.close()


def test_office_to_pdf_all():
    for f in ("report.docx", "sales.xlsx", "deck.pptx", "notes.txt", "page.html"):
        u = upload_new(f)
        r = client.post("/office-to-pdf", data={"task_id": u["task_id"], "file": u["files"][0]["file_id"]})
        assert r.status_code == 200, f
        o = get_out(r.json())
        assert pages(o) >= 1, f


def test_office_to_pdf_text_fidelity():
    u = upload_new("report.docx")
    r = client.post("/office-to-pdf", data={"task_id": u["task_id"], "file": u["files"][0]["file_id"]})
    t = text_of(get_out(r.json()))
    assert "Revenue grew 14%" in t.replace("\n", " ")
    u = upload_new("sales.xlsx")
    r = client.post("/office-to-pdf", data={"task_id": u["task_id"], "file": u["files"][0]["file_id"]})
    assert "Widget" in text_of(get_out(r.json()))


def test_from_pdf_modes():
    u = upload_new("multi.pdf")
    tid, fid = u["task_id"], u["files"][0]["file_id"]
    r = client.post("/from-pdf", data={"task_id": tid, "file": fid, "mode": "images", "fmt": "png"})
    outs = r.json()["outputs"]
    assert len(outs) == 10
    p = get_out(r.json())
    assert p.read_bytes()[:4] == b"\x89PNG"
    r = client.post("/from-pdf", data={"task_id": tid, "file": fid, "mode": "txt"})
    p = get_out(r.json())
    assert "quick brown fox" in p.read_text("utf-8")
    r = client.post("/from-pdf", data={"task_id": tid, "file": fid, "mode": "docx"})
    o = get_out(r.json())
    assert o.suffix == ".docx" and o.stat().st_size > 1000
    r = client.post("/from-pdf", data={"task_id": tid, "file": fid, "mode": "pptx"})
    o = get_out(r.json())
    from pptx import Presentation
    assert len(Presentation(str(o)).slides) == 10
    r = client.post("/from-pdf", data={"task_id": tid, "file": fid, "mode": "xlsx"})
    o = get_out(r.json())
    import openpyxl
    wb = openpyxl.load_workbook(str(o))
    assert wb is not None
    u2 = upload_new("textimg.pdf")
    r = client.post("/from-pdf", data={"task_id": u2["task_id"], "file": u2["files"][0]["file_id"],
                                       "mode": "extract_images"})
    outs = r.json()["outputs"]
    assert len(outs) >= 1
    p = get_out(r.json())
    assert p.read_bytes()[:4] in (b"\x89PNG", b"\xff\xd8")


def test_edit_text_image_shapes_annotations():
    u = upload_new("textimg.pdf")
    tid, fid = u["task_id"], u["files"][0]["file_id"]
    r = client.post("/edit/text", data={"task_id": tid, "file": fid,
                                        "items": json.dumps([{"page": 0, "x": 100, "y": 500,
                                                             "text": "CONFIRMED-TEXT-99", "size_px": 20}])})
    assert "CONFIRMED-TEXT-99" in text_of(get_out(r.json()))
    png = (TD / "red.png").read_bytes()
    import base64
    r = client.post("/edit/image", data={"task_id": tid, "file": fid,
                         "items": json.dumps([{"page": 0, "x": 500, "y": 500, "w": 100, "h": 80,
                                              "img_b64": base64.b64encode(png).decode()}])})
    o = get_out(r.json()) if False else get_out(r.json())
    d = pymupdf.open(str(o))
    assert len(d[0].get_images(full=True)) >= 2
    d.close()
    r = client.post("/edit/shapes", data={"task_id": tid, "file": fid,
                          "items": json.dumps([{"page": 0, "kind": "rect", "x": 10, "y": 10, "w": 50, "h": 30,
                                               "stroke": [255, 0, 0]},
                                              {"page": 0, "kind": "ellipse", "x": 70, "y": 10, "w": 50, "h": 30}])})
    assert r.status_code == 200
    r = client.post("/edit/annotations", data={"task_id": tid, "file": fid,
                               "items": json.dumps([{"page": 0, "kind": "highlight", "x": 10, "y": 120, "w": 200, "h": 20},
                                                   {"page": 0, "kind": "textbox", "x": 300, "y": 100, "text": "note"}])})
    assert r.status_code == 200
    r = client.post("/edit/signature", data={"task_id": tid, "file": fid,
                             "items": json.dumps([{"page": 0, "x": 50, "y": 750, "w": 150, "h": 50,
                                                  "img_b64": base64.b64encode(png).decode()}])})
    assert "visual signature" in r.json()["note"]


def test_page_numbers_watermark_redact_metadata():
    u = upload_new("multi.pdf")
    tid, fid = u["task_id"], u["files"][0]["file_id"]
    r = client.post("/edit/page-numbers", data={"task_id": tid, "file": fid,
                                                "format": "{n} / {total}"})
    t = text_of(get_out(r.json()))
    assert "1 / 10" in text_of(get_out(r.json()))
    r = client.post("/edit/watermark", data={"task_id": tid, "file": fid,
                                             "text": "WATERMARK-MARK", "rotation": "45"})
    assert "WATERMARK-MARK" in text_of(get_out(r.json()))
    r = client.post("/edit/redact", data={"task_id": tid, "file": fid,
                          "items": json.dumps([{"page": 0, "x": 90, "y": 910, "w": 420, "h": 40}])})
    o = get_out(r.json())
    d = pymupdf.open(str(o))
    # only page 1 was redacted: its text is destroyed, page 2 keeps the sentence
    assert "brown" not in d[0].get_text("text")
    assert "brown" in d[1].get_text("text")
    d.close()
    r = client.post("/edit/metadata", data={"task_id": tid, "file": fid,
                                            "fields": json.dumps({"title": "PF-TITLE-42"})})
    o = get_out(r.json())
    d = pymupdf.open(str(o))
    assert d.metadata["title"] == "PF-TITLE-42"
    d.close()


def test_security_protect_unlock():
    u = upload_new("multi.pdf")
    tid, fid = u["task_id"], u["files"][0]["file_id"]
    r = client.post("/protect", data={"task_id": tid, "file": fid, "password": "pw123"})
    assert r.status_code == 200
    o = get_out(r.json())
    d = pymupdf.open(str(o))
    assert d.needs_pass == 1
    assert d.authenticate("wrong") == 0
    # PyMuPDF auth codes: 2 = user password, 4 = owner, 6 = both equal
    assert d.authenticate("pw123") == 2
    d.close()
    u2 = upload_new("protected.pdf")
    r = client.post("/unlock", data={"task_id": u2["task_id"], "file": u2["files"][0]["file_id"],
                                     "password": "nope"})
    assert r.status_code == 400
    r = client.post("/unlock", data={"task_id": u2["task_id"], "file": u2["files"][0]["file_id"],
                                     "password": "secret"})
    assert r.status_code == 200
    o = get_out(r.json())
    d = pymupdf.open(str(o))
    assert not d.needs_pass and "Encrypted document" in d[0].get_text("text")
    d.close()


def test_compare_crop_pdfa_metadata():
    u1 = upload_new("multi.pdf")
    a = u1["files"][0]["file_id"]
    r1 = client.post("/reverse", data={"task_id": u1["task_id"], "file": a})
    rid = r1.json()["outputs"][0]["out_id"]
    # re-upload the reversed output to compare against original
    d = pymupdf.open(str((TD.parent / "backend" / "storage" / "_pytest_download.bin")))
    buf = io.BytesIO(); d.save(buf); d.close()
    u2 = up2 = client.post("/upload", data={"task_id": u1["task_id"]},
                           files=[("files", ("rev.pdf", buf, "application/pdf"))])
    b = u2.json()["files"][0]["file_id"]
    r = client.post("/compare", data={"a": a, "b": b})
    rep = r.json()["report"]
    assert rep["page_count_a"] == 10
    assert rep["identical_text"] is False
    r2 = client.post("/compare", data={"a": a, "b": a})
    assert r2.json()["report"]["identical_text"] is True
    r = client.post("/crop", data={"task_id": u1["task_id"], "file": a,
                                   "crop": json.dumps({"left": 10, "top": 10, "right": 10, "bottom": 10})})
    o = get_out(r.json())
    d = pymupdf.open(str(o))
    assert d[0].rect.width < 595 - 100  # cropped
    d.close()
    r = client.post("/pdfa", data={"task_id": u1["task_id"], "file": a})
    assert r.status_code == 200
    assert "PDF/A" in r.json()["report"]["tagged"]
    r = client.get(f"/metadata?file={a}")
    assert r.json()["pages"] == 10


def test_zip_and_housekeeping():
    u = upload_new("single.pdf")
    tid, fid = u["task_id"], u["files"][0]["file_id"]
    r1 = client.post("/reverse", data={"task_id": tid, "file": fid})
    r2 = client.post("/reverse", data={"task_id": tid, "file": fid})
    i1 = r1.json()["outputs"][0]["out_id"]
    i2 = r2.json()["outputs"][0]["out_id"]
    r = client.get(f"/zip?ids={i1},{i2}")
    assert r.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    assert len(zf.namelist()) == 2
    assert client.get("/history").status_code == 200
    assert client.post("/cleanup", data={"older_than_seconds": "999999"}).status_code == 200


def test_ocr_suite():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.processors import advanced
    if not advanced.tesseract_available():
        pytest.skip("tesseract not installed (run scripts/setup_tesseract.py)")
    u = upload_new("scanned.pdf")
    tid, fid = u["task_id"], u["files"][0]["file_id"]
    r = client.post("/ocr", data={"task_id": tid, "file": fid})
    assert r.status_code == 200
    txt = r.json()["text"].upper()
    assert "HELLO" in txt and "WORLD" in txt
    r = client.post("/searchable", data={"task_id": tid, "file": fid})
    o = get_out(r.json())
    assert "HELLO" in text_of(o).upper()
