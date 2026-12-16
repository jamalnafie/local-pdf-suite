"""Live end-to-end check: exercises every PageForge tool over real HTTP against
the running uvicorn server on 127.0.0.1:8000 using files from test_data/.
Run: .venv/Scripts/python.exe scripts/e2e_http.py
"""
from __future__ import annotations
import io, json, sys, time
from pathlib import Path

import httpx

import pymupdf

BASE = "http://127.0.0.1:8000"
TD = Path(__file__).resolve().parents[1] / "test_data"

failures: list[str] = []


def check(name: str, ok: bool, detail: str = ""):
    tag = "OK  " if ok else "FAIL"
    print(f"[{tag}] {name} {detail}")
    if not ok:
        failures.append(name)


def upload(names, task=None):
    files = [("files", (n, (TD / n).read_bytes(), "application/octet-stream"))
             for n in names]
    data = {} if task is None else {"task_id": task}
    r = cli.post("/upload", data=data, files=files)
    assert r.status_code == 200, r.text
    return r.json()


def out_file(js, i=0) -> bytes:
    out = js["outputs"][i]
    r = cli.get(f"/download/{out['out_id']}", params={"name": out["name"]})
    assert r.status_code == 200, r.text
    return r.content


def pages(b: bytes) -> int:
    d = pymupdf.open(stream=b, filetype="pdf")
    n = d.page_count
    d.close()
    return n


def text_of(b: bytes) -> str:
    d = pymupdf.open(stream=b, filetype="pdf")
    t = "\n".join(d[i].get_text("text") for i in range(d.page_count))
    d.close()
    return t


cli = httpx.Client(base_url=BASE, timeout=120)

# health & privacy
r = cli.get("/health")
check("health", r.status_code == 200 and r.json()["ok"] is True)

# organize: merge / split / extract / remove / reverse / duplicate / rotate
u = upload(["multi.pdf"])
tid = u["task_id"]
fid = u["files"][0]["file_id"]
u2 = upload(["single.pdf"], tid)
bid = u2["files"][0]["file_id"]

r = cli.post("/merge", data={"task_id": tid, "files": f"{fid},{bid}"})
check("merge", pages(out_file(r.json())) == 11, "11 pages")

r = cli.post("/split", data={"task_id": tid, "file": fid, "mode": "ranges",
                            "ranges": "1-3;8-9"})
js = r.json()
check("split ranges", len(js["outputs"]) == 2 and pages(out_file(js, 0)) == 3)
r = cli.post("/split", data={"task_id": tid, "file": fid, "mode": "individual"})
check("split individual", len(r.json()["outputs"]) == 10)

r = cli.post("/extract", data={"task_id": tid, "file": fid, "pages": "2,4-5"})
check("extract", pages(out_file(r.json())) == 3 and "page 5 of 10" in text_of(out_file(r.json())))
r = cli.post("/remove", data={"task_id": tid, "file": fid, "pages": "1-9"})
check("remove", pages(out_file(r.json())) == 1)
r = cli.post("/reverse", data={"task_id": tid, "file": fid})
check("reverse", "page 10 of 10" in text_of(out_file(r.json())))
r = cli.post("/duplicate", data={"task_id": tid, "file": fid, "page": 0, "times": 2})
check("duplicate", pages(out_file(r.json())) == 12)
r = cli.post("/rotate", data={"task_id": tid, "file": fid, "pages": "1-3", "delta": 90})
o = out_file(r.json())
d = pymupdf.open(stream=o, filetype="pdf")
check("rotate", d[0].rotation == 90 and d[3].rotation == 0)
d.close()
spec = json.dumps([{"page": i, "rotation": 0} for i in range(9, -1, -1)])
r = cli.post("/workspace-apply", data={"task_id": tid, "file": fid, "spec": spec})
check("workspace-apply", "page 10 of 10" in text_of(out_file(r.json())))
srcs = json.dumps([{"file": fid, "pages": [{"page": 0}, {"page": 1}]},
                   {"file": bid, "pages": [{"page": 0, "rotation": 90}]}])
r = cli.post("/organize-multi", data={"task_id": tid, "sources": srcs})
d = pymupdf.open(stream=out_file(r.json()), filetype="pdf")
check("organize-multi", r.json()["pages"] == 3 and d[2].rotation == 90)
d.close()

# optimize / repair
u3 = upload(["large.pdf"])
r = cli.post("/optimize", data={"task_id": u3["task_id"], "file": u3["files"][0]["file_id"],
                                "level": "high"})
rep = r.json()["report"]
check("optimize compress", rep["new_size"] < rep["original_size"],
      f"{rep['original_size']} -> {rep['new_size']}")
u4 = upload(["textimg.pdf"])
r = cli.post("/optimize", data={"task_id": u4["task_id"], "file": u4["files"][0]["file_id"],
                                "level": "high", "strip_metadata": "true"})
check("optimize strip meta", r.status_code == 200 and pages(out_file(r.json())) >= 1)
u5 = upload(["corrupted.pdf"])
r = cli.post("/repair", data={"task_id": u5["task_id"], "file": u5["files"][0]["file_id"]})
check("repair", r.json()["report"]["repaired"] is True)

# convert to pdf
u6 = upload(["red.jpg", "green.jpg"])
r = cli.post("/to-pdf", data={"task_id": u6["task_id"],
                              "files": f'{u6["files"][0]["file_id"]},{u6["files"][1]["file_id"]}'})
check("images->pdf", r.json()["pages"] == 2)
for f in ("report.docx", "sales.xlsx", "deck.pptx", "notes.txt", "page.html"):
    uu = upload([f])
    r = cli.post("/office-to-pdf", data={"task_id": uu["task_id"], "file": uu["files"][0]["file_id"]})
    check(f"office {f}", r.status_code == 200 and pages(out_file(r.json())) >= 1)

# convert from pdf
uu = upload(["multi.pdf"])
tid2, fid2 = uu["task_id"], uu["files"][0]["file_id"]
r = cli.post("/from-pdf", data={"task_id": tid2, "file": fid2, "mode": "images", "fmt": "png"})
check("pdf->images", len(r.json()["outputs"]) == 10)
r = cli.post("/from-pdf", data={"task_id": tid2, "file": fid2, "mode": "txt"})
b = out_file(r.json())
check("pdf->txt", b"quick brown fox" in b)
r = cli.post("/from-pdf", data={"task_id": tid2, "file": fid2, "mode": "docx"})
check("pdf->docx", out_file(r.json())[:2] == b"PK" and len(out_file(r.json())) > 1000)
r = cli.post("/from-pdf", data={"task_id": tid2, "file": fid2, "mode": "xlsx"})
check("pdf->xlsx", out_file(r.json())[:2] == b"PK")
r = cli.post("/from-pdf", data={"task_id": tid2, "file": fid2, "mode": "pptx"})
check("pdf->pptx", out_file(r.json())[:2] == b"PK")
uu = upload(["textimg.pdf"])
r = cli.post("/from-pdf", data={"task_id": uu["task_id"], "file": uu["files"][0]["file_id"],
                                "mode": "extract_images"})
check("extract embedded images", len(r.json()["outputs"]) >= 1)

# edit
uu = upload(["textimg.pdf"])
tid3, fid3 = uu["task_id"], uu["files"][0]["file_id"]
r = cli.post("/edit/text", data={"task_id": tid3, "file": fid3,
                                 "items": json.dumps([{"page": 0, "x": 100, "y": 500,
                                                       "text": "LIVE-E2E-TEXT", "size_px": 20}])})
check("edit text", "LIVE-E2E-TEXT" in text_of(out_file(r.json())))
import base64
png = base64.b64encode((TD / "red.png").read_bytes()).decode()
r = cli.post("/edit/image", data={"task_id": tid3, "file": fid3,
                                  "items": json.dumps([{"page": 0, "x": 500, "y": 500,
                                                        "w": 100, "h": 80, "img_b64": png}])})
check("edit image", r.status_code == 200 and len(out_file(r.json())) > 1000)
r = cli.post("/edit/shapes", data={"task_id": tid3, "file": fid3,
                                   "items": json.dumps([{"page": 0, "kind": "rect", "x": 10,
                                                         "y": 10, "w": 50, "h": 30,
                                                         "stroke": [255, 0, 0]}])})
check("edit shapes", r.status_code == 200)
r = cli.post("/edit/annotations", data={"task_id": tid3, "file": fid3,
                                        "items": json.dumps([{"page": 0, "kind": "highlight",
                                                             "x": 10, "y": 120, "w": 200, "h": 20}])})
check("edit annotations", r.status_code == 200)
r = cli.post("/edit/signature", data={"task_id": tid3, "file": fid3,
                                      "items": json.dumps([{"page": 0, "x": 50, "y": 750,
                                                           "w": 150, "h": 50, "img_b64": png}])})
check("edit signature", "visual signature" in r.json().get("note", ""))
uu = upload(["multi.pdf"])
tid4, fid4 = uu["task_id"], uu["files"][0]["file_id"]
r = cli.post("/edit/page-numbers", data={"task_id": tid4, "file": fid4})
check("edit page numbers", "1 / 10" in text_of(out_file(r.json())))
r = cli.post("/edit/watermark", data={"task_id": tid4, "file": fid4, "text": "WATERMARK-LIVE"})
check("edit watermark", "WATERMARK-LIVE" in text_of(out_file(r.json())))
r = cli.post("/edit/redact", data={"task_id": tid4, "file": fid4,
                                   "items": json.dumps([{"page": 0, "x": 90, "y": 910,
                                                         "w": 420, "h": 40}])})
d = pymupdf.open(stream=out_file(r.json()), filetype="pdf")
check("edit redact permanent", "brown" not in d[0].get_text("text")
      and "brown" in d[1].get_text("text"))
d.close()
r = cli.post("/edit/metadata", data={"task_id": tid4, "file": fid4,
                                     "fields": json.dumps({"title": "LIVE-TITLE-7"})})
d = pymupdf.open(stream=out_file(r.json()), filetype="pdf")
check("edit metadata", d.metadata["title"] == "LIVE-TITLE-7")
d.close()
r = cli.get("/metadata", params={"file": fid4})
check("metadata extract", r.json()["pages"] == 10)

# security
r = cli.post("/protect", data={"task_id": tid4, "file": fid4, "password": "pw123"})
b = out_file(r.json())
d = pymupdf.open(stream=b, filetype="pdf")
check("protect", d.needs_pass == 1 and d.authenticate("pw123") == 2)
d.close()
uu = upload(["protected.pdf"])
r = cli.post("/unlock", data={"task_id": uu["task_id"], "file": uu["files"][0]["file_id"],
                              "password": "secret"})
d = pymupdf.open(stream=out_file(r.json()), filetype="pdf")
check("unlock", not d.needs_pass and "Encrypted document" in d[0].get_text("text"))
d.close()

# advanced: ocr / searchable / compare / crop / pdfa
uu = upload(["scanned.pdf"])
r = cli.post("/ocr", data={"task_id": uu["task_id"], "file": uu["files"][0]["file_id"]})
check("ocr text", "HELLO" in r.json()["text"].upper() and "WORLD" in r.json()["text"].upper())
r = cli.post("/searchable", data={"task_id": uu["task_id"], "file": uu["files"][0]["file_id"]})
check("searchable pdf", "HELLO" in text_of(out_file(r.json())).upper())
uu = upload(["multi.pdf"])
fid5 = uu["files"][0]["file_id"]
r = cli.post("/compare", data={"a": fid5, "b": fid5})
check("compare identical", r.json()["report"]["identical_text"] is True)
r = cli.post("/crop", data={"task_id": uu["task_id"], "file": fid5,
                            "crop": json.dumps({"left": 10, "top": 10, "right": 10, "bottom": 10})})
d = pymupdf.open(stream=out_file(r.json()), filetype="pdf")
check("crop", d[0].rect.width < 595 - 100)
d.close()
r = cli.post("/pdfa", data={"task_id": uu["task_id"], "file": fid5})
check("pdfa", "PDF/A" in r.json()["report"]["tagged"])

# housekeeping: thumb / zip / history / cleanup
r = cli.get("/thumb", params={"file_id": fid5, "page": 2, "dpi": 60})
check("thumb", r.status_code == 200 and r.content[:4] == b"\x89PNG")
i1 = r.json().get("outputs", [{}])[0].get("out_id") if r.headers.get("content-type", "").startswith("application/json") else None
zids = [i1] if i1 else []
r1 = cli.post("/reverse", data={"task_id": uu["task_id"], "file": fid5})
zids = [r1.json()["outputs"][0]["out_id"], r1.json()["outputs"][0]["out_id"]]
r = cli.get("/zip", params={"ids": ",".join(zids)})
import zipfile
zf = zipfile.ZipFile(io.BytesIO(r.content))
check("zip download", r.status_code == 200 and len(zf.namelist()) == 2)
check("history", cli.get("/history").status_code == 200)
check("cleanup", cli.post("/cleanup", data={"older_than_seconds": "999999"}).status_code == 200)

print()
if failures:
    print(f"FAILED: {len(failures)} -> {failures}")
    sys.exit(1)
print(f"ALL {len(failures) == 0 and 'OK'} CHECKS PASSED — all tools work over live HTTP")
