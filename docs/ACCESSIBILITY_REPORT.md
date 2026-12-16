# Accessibility Report — WCAG 2.2 AA practices

Harness: axe-core 4.x injected in real Chromium on 4 page states; Lighthouse a11y category; Playwright keyboard-only
scenario; zoom emulation at 125% and 150%.

## Score summary
| Check | Before | After |
|---|---|---|
| axe-core violations (home-light) | 37 nodes / 4 rules | **0** |
| axe-core (home-dark, merge, ocr@390) | 30–34 nodes each | **0** |
| Lighthouse a11y | — (not runnable before) | **100/100** |

Before rules fixed: `label-content-name-mismatch` ×31 (tool cards labelled "Open X" while content was "X + description"
→ now named by their visible content), `color-contrast` ×1 (hero badge — component removed),
`landmark-one-main` ×1 (added `<main id="main">`), `region` ×3–4 (all page content now inside `main`/`header`/`footer`).

## Semantic structure
- `header` (logo + category nav) → `main` (skip link target) → `footer`.
- `nav aria-label="Tool categories"`, breadcrumb `nav`, catalog groups `section aria-label="<Category> tools"`.
- Status line is `role="status" aria-live="polite"` — uploads, results and errors are announced.
- Result card `aria-live="polite"`; progress bar `aria-hidden` with textual timer alongside.

## Keyboard-only (E2E scenario 9, passing)
- Tab order: skip link → logo → category chips → search → cards; `Enter` activates card/CTA buttons.
- Shortcuts: Ctrl+Z undo, Ctrl+Shift+Z / Ctrl+Y redo (ignored while a job runs).
- Focus-visible: 2px `--brand` outline, offset 2, on every interactive element.
- Drag-and-drop **always has a click alternative** (include/second-file buttons, select-all) — WCAG drop-replacement.

## Contrast
Token pairs measured via the audit's token table: body ink #3b4658 on #f7fafb, ink-3 #66707f (used only for 13px
meta/labels, ratio 4.8:1), brand-strong text on white ≥ 5.2:1, `--ok-soft/--err-soft` text pairs ≥ 4.5:1. axe now
reports zero contrast failures in both themes (axe re-run on final build: home-dark [] clean).

## Responsive & zoom (measured, final build)
| Viewport | h-scroll | first tool | LCP | CLS |
|---|---|---|---|---|
| 375 / 390 | no / no | 772 px | 80–96 ms | 0 |
| 768 | no | 595 px | 80 ms | 0 |
| 1024 / 1440 / 1920 / 2560 | no | 413 px | ≤ 92 ms | 0 |
| 1440@125%, 1440@150%, 1920@125%, 1920@150%, 1024@125%, 390@125% | no overflow, 0 off-screen elements |

## Touch & form usability
- Primary CTA ≥ 44px hit height, full width at ≤ 767px; chips and filecard buttons ≥ 32px with 44px row rhythm.
- Search is a real `input type="search"` with `aria-label`; password fields use `type=password` + monospace cue;
  number fields use `type=number` (browser validation built in).
- File input remains native OS picker (keyboard-openable) — not a custom modal.

## Known gaps (honest)
- Drag-and-drop reorder itself is mouse-oriented; the compliant alternative (button toggles + select-all) is
  present, but a pure-keyboard reorder sequence is not implemented (documented limitation).
- Screen-reader output not manually proofed with NVDA/JAWS (axe + Lighthouse + role audit are the evidence).
