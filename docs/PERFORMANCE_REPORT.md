# Performance Report — before vs after

All numbers are measured, not estimated. Harness: `frontend/audit.mjs` (Playwright + buffered PerformanceObserver
for LCP/CLS, content-length accounting per request) + Lighthouse 13.8 (`reports/lighthouse.json`).
Before-bundle rebuilt from the original App/styles sources; after-bundle is the current `dist/`.

## Bundle
| Metric | Before | After |
|---|---|---|
| JS raw | 245.2 kB | 252.8 kB (+7.6 kB for search, suggestions, recents, undo history, error mapping) |
| JS gzip | 76.7 kB | 78.9 kB |
| CSS raw | 12.0 kB | 16.1 kB (token layer + new components) |
| CSS gzip | 3.0 kB | 3.6 kB |
| Requests per page load | 3 | 3 |
| Total page bytes | ~258 kB | ~270 kB |

No new runtime dependencies were added (axe-core/lighthouse are dev-only).

## Runtime (7 viewports 375→2560)
| Metric | Before | After |
|---|---|---|
| LCP | 84–92 ms | 72–92 ms (local static; paint dominated by engine, not network) |
| CLS | 0 | 0 |
| First tool card top | 1118 px @375, 668 px @1440 | 772 px @375–390, 413 px @1024+ |
| Horizontal overflow | none | none |

## Lighthouse (production build, served by FastAPI)
| Category | Score |
|---|---|
| Performance | 100/100 — LCP 960 ms (target < 2500 ✓), CLS 0 (target < 0.1 ✓), TBT 0 ms |
| Accessibility | 100/100 |
| Best practices | 100/100 |

INP is not measurable in a lab navigation (no sustained input); TBT 0 ms is the closest proxy — reported as
limitation, not as a fake number.

## Memory / large-document handling
- Page editor renders at most **60 thumbnail requests** regardless of page count (200-page `large.pdf` → exactly
  60 `<img>` in DOM, pagination row present). Before: all 200 thumbs requested at once.
- Thumbnails are `<img loading="lazy">`; object URLs are not accumulated (data URLs only for user-picked images).
- Obsolete async is guarded: one job at a time (`running` gate), timers cleared on finish, keyboard shortcuts
  disabled mid-run.

## React efficiency
- Single-component architecture kept (no rewrite per mission); state is immutable snapshots so React's structural
  sharing skips untouched subtrees; `runTool` guards prevent duplicate POSTs.
- Debouncing was unnecessary: catalog is 34 items, filter is O(n) per keystroke (<0.1 ms).
- Web Worker: not introduced — no expensive client-side work exists (PDF ops run in the local backend already off
  the main thread by process). Documented as a deliberate non-dependency.

## Regression
- Backend: `pytest tests` → 19 passed (9.2 s) after every frontend phase.
- Frontend E2E: 10 scenarios, real endpoints, no mocks → 10 passed.
