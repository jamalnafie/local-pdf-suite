# UX/UI Audit — BEFORE (baseline of the original frontend)

Method: the app was opened in a real browser (Playwright + Chromium) and measured, not judged by eye:
8 viewport screenshots, axe-core injected on 4 page states (home light/dark, tool page, tool page at 390 px),
per-viewport metrics (LCP, CLS, first-tool position, request count, horizontal overflow), Lighthouse
(equivalent harness), plus interaction walkthroughs with real files from `test_data/`.

## Critical

| # | Finding | Evidence |
|---|---|---|
| C1 | 37 axe violations across the app, 32 of them `serious`: `label-content-name-mismatch` x31 (tool cards' `aria-label` did not contain their visible text), `color-contrast` on the home badge | axe-core: home-light 4 rules, home-dark 3 rules |
| C2 | No `<main>` landmark (`landmark-one-main`) and 3–4 `region` violations — content sits in bare `<div>`s, so screen-reader users get no structural navigation | axe-core, all pages |
| C3 | Raw backend error strings surfaced to users (e.g. `processing error: ValueError: …`); no cause, no next step, session often requires a manual restart | corrupted.pdf walkthrough |
| C4 | First tool card on mobile sits at 1118 px — below 2.5 viewports of hero/marketing before any tool is reachable | measured `first_tool_top` at 375/390 px |

## High

| # | Finding |
|---|---|
| H1 | No search, no suggestions, no recently/frequently used state: discovering one of 34 tools means scanning a wall of identical cards |
| H2 | No progressive disclosure: every tool page shows all fields flat, including x/y/w/h geometry, dpi, tile modes — beginner overload on first contact |
| H3 | Marketing sections (hero + badge + privacy banner) precede the catalog; functionality is below the fold at every width |
| H4 | 200-page document dumps all 200 thumbnail `<img>` requests at once in the page editor (no virtualization, no pagination) |
| H5 | No undo/redo and no keyboard shortcuts: destructive actions (remove file, reorder) are one-way |

## Medium

| # | Finding |
|---|---|
| M1 | Download action visually equal to secondary actions; no ZIP-all, no original-vs-result size readout |
| M2 | Progress state shows a generic sweep animation and a timer only — no operation name or which files are processing |
| M3 | No select-all / deselect-all for multi-file tools; merge order only editable by re-clicking each card |
| M4 | Related-tool navigation absent: after a failed operation the user has no path to the fixing tool ("repair", "remove password") |
| M5 | Error guidance absent for the two most common recoverable cases (expired session file, password-protected PDF) |

## Low

| # | Finding |
|---|---|
| L1 | No category grouping — cards differ only by icon, category label buried |
| L2 | Radius/shadow/spacing values ad-hoc (no token layer); badge and hero gradients read as generic-AI decoration |
| L3 | `prefers-reduced-motion` respected only for the sweep; hover transitions unthemed |

## What was already good (kept)

- One consistent stroke icon set, no emojis.
- Real drag-and-drop reordering for files and pages.
- Honest timer during processing (no invented percentages).
- Privacy model (all-local) genuinely implemented in the backend.
