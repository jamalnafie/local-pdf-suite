# Reverse-Engineering Report — iLovePDF.com (Phase 1)

Date: 2026-12-14. Methodology: REA (`capture_browser_scenario`, `inspect_analysis_view`, `export_web_scripts`) driving a provider-launched Chromium (Chromium 158.0.8127.88) plus Browser-Use DOM inspection. Only publicly reachable pages were observed. Captured script bytes were analyzed statically; no protected/proprietary code was reused.

## 1. Evidence collected (REA)

- Scenario A — homepage `https://www.ilovepdf.com/`: evidence `ev_3f6bd7ac…` (34 network transactions; DOM, network request/response bodies, headers retained). Scripts exported to `reports/rea_scripts/` (manifest.json + digest-verified files).
- Scenario B — tool page `https://www.ilovepdf.com/merge_pdf`: evidence `ev_5aaaa5b0…` (54 transactions, incl. 8 fetch + 1 xhr).
- Static analysis of downloaded bundles `web.c64268a.js` (281,827 B, mostly third-party: Sentry, iubenda) and `app.c64268a.js` (849,837 B, the tool-page application) in `reports/rea_scripts/`.
- Browser-Use DOM studies of homepage, `/merge_pdf`, `/organize-pdf` (element ids/classes, labels, state flags).

## 2. Site/tool inventory observed (30 tools + extras)

Homepage nav groups tools into categories; footer/second menu repeats them by popularity. Observed tool routes:

Organize: merge_pdf, split_pdf, organize-pdf, remove-pages (as split variant), rotate_pdf, add_pdf_page_number, crop-pdf
Optimize: compress_pdf, repair-pdf, convert-pdf-to-pdfa
Convert→PDF: jpg_to_pdf, word_to_pdf, powerpoint_to_pdf, excel_to_pdf, html-to-pdf, scan-pdf
Convert←PDF: pdf_to_jpg, pdf_to_word, pdf_to_powerpoint, pdf_to_excel, pdf-to-markdown, ocr-pdf
Edit: edit-pdf, pdf_add_watermark, pdf-forms
Security: unlock_pdf, protect-pdf, sign-pdf, redact-pdf
Advanced/compare: compare-pdf, scan/ocr
AI (not to be replicated locally without model: pdf-summarize, translate-pdf)

Tool-route fragment usage observed: `/split_pdf#split,extract` — same page hosts several modes selectable via URL fragment.

## 3. Client architecture findings

- Two page bundles: `dist/js/web.*.js` for marketing pages; `dist/js/app.*.js` for tool pages (loaded only on tool routes). CSS `dist/css/app.*.css`.
- Upload: `js/plupload/plupload.full.min.js` (Plupload) — chunked multipart uploads. The app configures `uploadUrl = workerServer + "/" + apiVersion + "/upload"`.
- Processing service is a separate origin: `service.ilovepdf.com` (`servicedev`/`servicestaging` variants in the bundle). Per-session worker selection: `this.workerServer = this.servers[Math.floor(...)]`, health check via `<workerServer>/status.json` (checks `status=="down"` → `changeServer()`), `/ping` also present.
- Task model: files uploaded to `<workerServer>/<apiVersion>/upload`; a task/session id ties them; processing triggered via `workerServer + "/run"`; results polled through `<workerServer>/status.json`; page previews served as `workerServer + "/thumbnails/<taskId>"` and `…/thumbnails/<task>/<page>`.
- Client also references a chained-tool concept (`chainTool.getFileUrl`) enabling multi-step workflows for logged-in users, and `/user/workflows` routes.
- Rendering: `js/pdfjs/pdf.min.js` (PDF.js) used client-side in addition to server thumbnails.
- Analytics/trust: `evt.ilovepdf.com` pixel beacons (pageview + events), trust badges `/img/trust/ssl.svg`, `/pdf.svg`, `/iso.svg` (HTTPS, PDF-only, ISO standards messaging), happy/sad result icons `/img/icons/happy.svg|sad.svg`, `/img/filetype/damaged.svg` for invalid files.

## 4. Tool-page UX anatomy (from DOM + bundle strings)

Layout per tool page (ids observed):
- `H1 .tool__header__title` ("Merge PDF files") + `H2 .tool__header__subtitle` — plain-language instruction.
- Step bar (3 steps): upload → options → download; state classes `browser-needs-polyfill`, `lang-en-US` on body.
- Drop zone "Drop your PDFs here" + `A#pickfiles` button labelled "Upload your file and transform it. Select PDF file" (state class `uploader__btn … active` toggles as workflow advances), `A#uploadDisk` ("Upload from computer."), plus cloud pickers `#gdrive_file_selector`, `#dropbox_file_selector` (cloud — explicitly NOT replicated in a local tool).
- Options panel: `DIV#organize.option__panel option__panel--active` (organize) with `option__panel__title/content`, per-tool toggle anchors with `btn-icon` ids (`#orderByName`, `#toggleCover`, `#orderByPage`, `#orderByMix`, `#settingsToogle`), "Reset all" float control. Organize subtitle: "Sort, add and delete PDF pages. Drag and drop the pages…" — page thumbnails are drag/drop reorderable.
- Processing button per tool (step-2 CTA), progress bar (`.progressBar`, `progress-bar`, 10 `progress` refs in bundle), then result area with download CTA + `happy/sad` icons; "Back to upload" loop for more files.
- Responsive: `show--sm`/`hide--sm` classes drive mobile variants; i18n via `lang-*` body class + 47 language route variants.

## 5. UX/behavior patterns to replicate (independently)

1. Homepage = tool card grid by category + search; each card → dedicated tool page.
2. Tool page = header (title/subtitle) → upload area (drag/drop + button) → tool options → single "process" CTA → progress → download area with "back to upload" loop.
3 Per-file cards show: name, size, page count, thumbnails; files removable pre-processing.
4. Progress: real upload % + processing progress bar; success/failure iconography.
5. Privacy messaging front-and-center ("your files never leave your machine" — for us: strictly local processing).
6. Error states for damaged files (`damaged.svg` analog), invalid type, oversize.

## 6. What we will NOT copy

- Their service endpoints, task-service protocol, branding ("iLovePDF" name, horse logo, colors/wordmarks), Plupload/cloud pickers, analytics, ad stack, Premium/paywall features, AI summarizer/translate (no local LLM dependency in core suite).

## 7. Independent architecture chosen

- Brand: **PageForge — Local PDF Suite** (original name/identity, teal/violet palette, Lucide icons).
- Front: React + TypeScript + Vite + Tailwind + PDF.js; upload via native fetch/XHR (no Plupload).
- Back: FastAPI/Uvicorn/Pydantic on 127.0.0.1:8000 implementing the same user-visible workflow: upload store (session ids) → options → `/api/tools/{id}/run` → progress endpoint (analog of status.json) → local thumbnail endpoint (analog of /thumbnails) → download.
- Processing engines (all local, open source): pikepdf (encrypt/repair/optimize/metadata), PyMuPDF (organize/merge/split/rotate/watermark/redact/render/text+shapes/crop/compare/HTML→PDF via Story/OCR searchable overlay), Pillow, python-docx/openpyxl/python-pptx (Office round-trips), pdf2docx, pdfplumber. OCR via locally-bundled Tesseract binaries (downloaded once at setup; not an online service at runtime).
