# UX Improvements — what changed and why

## Homepage
- Marketing hero + badge replaced by a compact title band: one h1, one factual line (`34 tools: … no uploads`).
- Catalog now grouped by category with count per group; category chips in the header act as multi-select filters.
- Live search box (`type=search`, announced to a11y tree) + **"did you mean" suggestions** (containment, prefix,
  Levenshtein ≤ 2) when a query matches nothing.
- **Recently used tools** persisted in `localStorage` (`pf_recent`, max 8) and surfaced above the catalog on return visits.
- First tool card now above the fold: 1118 px → 772 px (mobile), 668 px → 413 px (desktop).

## Journey Discover → Select → Upload → Configure → Process → Preview → Download
- Upload stays the oversized primary target (drag & drop + file picker); zone highlights during drag (`data-hot`).
- Configuration split into **essential fields first**, advanced fields inside `<details>Advanced settings</details>`
  (per-field `adv` flag in the registry — 18 fields demoted: geometry, dpi, tile, opacity, owner password…).
  Defaults are sensible: a beginner completes merge/split/optimize/convert without opening anything.
- Multi-file tools gained **Select all / Deselect all**; drag reorder for file order; per-card include toggles.
- Result card: success state, timing, output thumbs, **original → result size with % delta**, prominent per-file
  Download, ZIP-all when >1 output, "Run again / Try again", related-tools aside with links to repair/remove-password.

## Workspace (page editor)
- Thumbnail **virtualization: max 60 tiles rendered**, pagination controls (`‹ Previous pages / › Next pages`),
  label states the visible range ("showing 1–60"). Verified on `large.pdf` (200 pages) — exactly 60 tiles in DOM.
- Per-page ⟳ rotation, drag reorder, lazy `<img loading="lazy">` thumbs, reset control.

## Error handling & recovery
- `niceError()` maps raw backend strings to **what happened / why / next step** (size limit, corrupted, password-
  protected, expired session, backend offline, engine failure). Raw text kept as a secondary monospace line (≤200 chars,
  never a traceback).
- Files, selections and settings are preserved after every recoverable failure; "Try again" reruns without restart.
- Client-side kind guard fires **before** count guard, so "works on PDF files — notes.txt is not one" appears first.

## Undo / redo & keyboard
- Snapshot history (cap 40) over remove / reorder / rotate / select-all; visible Undo & Redo buttons + **Ctrl+Z /
  Ctrl+Shift+Z / Ctrl+Y** shortcuts.

## Micro-interactions
- Hover/press transitions 150ms; drag feedback; upload-zone hot state; selection outlines; live `role=status`
  announcements; honest timer + operation name during processing (no invented percentages);
  `prefers-reduced-motion` disables sweep and card lift.

## Interactions removed
- Scroll-to-first-tool at every viewport (0 scrolls now vs 1–3 before).
- Reading advanced settings to reach essentials (now 0 expands required for common tasks).
- Restart-after-failure loop (retry keeps task/session: −2 steps per failure).
- Re-clicking each card to select all files (1 click now).
