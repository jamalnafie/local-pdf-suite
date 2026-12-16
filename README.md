# PageForge — a local, private iLovePDF alternative

A PDF toolbox that runs **entirely on your machine**. FastAPI backend + React frontend +
open-source engines (PyMuPDF, pikepdf, pdf2docx, OpenXML, Tesseract). No file ever leaves your
computer, no cloud, no account.

## Features (all verified by automated tests)

- **Organize**: merge, split (ranges / single pages), extract, remove, reverse, duplicate,
  rotate, visual page-order editor (workspace), recombine across two documents
- **Optimize**: compress at 3 levels with size report, strip metadata, repair corrupted PDFs
- **Convert**: images/docx/xlsx/pptx/txt/html → PDF; PDF → images, txt, docx, xlsx, pptx,
  extracted embedded images
- **Edit**: add text, images, shapes, annotations (highlight/underline/strike), signature,
  page numbers, text watermark, metadata editor, permanent redaction
- **Security**: encrypt with password, remove password (files you own)
- **Advanced**: OCR (bundled Tesseract 5.5.5, 125 languages), searchable PDFs, text-based PDF
  comparison, crop, PDF/A conversion, metadata extraction
- **Housekeeping**: per-file previews, results ZIP download, usage history, one-click cleanup,
  dark/light mode, responsive & keyboard-accessible UI

Status of every item: see `FEATURE_STATUS.json` (60 done / 7 partial / 4 not implemented).
Not implemented: image watermark, granular PDF permissions, visual (pixel) diff compare.

## Requirements

- Python 3.11+ and Node 20+ (only for the UI)
- Optional: Tesseract OCR engine — installed by `scripts/setup_tesseract.py`
  (downloads free conda-forge binaries, resolves the full DLL dependency closure,
  verifies it with a PE import scan; needs `pip install zstandard pefile`)

## Quick start (Windows / PowerShell)

```powershell
cd local-pdf-suite
powershell -File scripts/start.ps1            # first run creates .venv, installs deps,
                                              # builds the OCR engine
# open http://127.0.0.1:8000   -> the app
# open http://127.0.0.1:8000/docs -> the API

powershell -File scripts/stop.ps1             # stop everything
```

With the frontend UI (built with Vite, served on :4173):

```powershell
powershell -File scripts/start.ps1 -Frontend
# open http://localhost:4173
```

### Manual backend start

```bash
cd local-pdf-suite
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt   # Windows
# (POSIX: .venv/bin/pip install -r backend/requirements.txt)
.venv/Scripts/python scripts/setup_tesseract.py   # optional, for OCR tools
cd backend && ../.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Manual frontend start

```bash
cd frontend
npm install
npm run dev          # dev at http://localhost:5173 (talks to backend on :8000)
npm run build        # production build in dist/
npm run preview      # serve the production build on :4173
```

## Tests

```bash
# backend (19 tests, incl. OCR of a real scanned PDF)
.venv/Scripts/python -m pytest backend/tests -q

# live end-to-end over a running server: all 28 tools, 41 checks
.venv/Scripts/python scripts/e2e_http.py

# frontend UI end-to-end (Playwright; expects backend on :8000)
cd frontend && npx playwright test
```

All three suites pass on a clean machine after `start.ps1` (verified 2026-12-15).

## Layout

```
backend/            FastAPI app
  app/api/tools.py  all endpoints
  app/processors/   organize / optimize / convert / edit / security / advanced engines
  third_party/tesseract/  bundled OCR (created by setup_tesseract.py)
  storage/          per-task uploads & outputs (never leaves your disk)
frontend/           React + Vite UI (App.tsx: workbench, tool catalog, page editor)
scripts/            setup_tesseract.py, e2e_http.py, start.ps1, stop.ps1
test_data/          fixture PDFs/images/office files
```

## Known limitations

- OCR languages offered in the UI: eng/fra/deu/spa (all 125 packs are installed and
  usable via the `lang` parameter).
- Progress reporting = elapsed time + status line, not a percentage bar.
- Compare is text-based (no pixel diff). Permissions granularity = full AES encryption only.
- Tesseract setup needs internet once; afterwards everything is offline.

## Privacy

Every operation is local: `http://127.0.0.1:8000` only, CORS is localhost-only,
uploads stay under `backend/storage/`, and `POST /cleanup` deletes old sessions.
