# Design System — PageForge v2

Benchmark sources (patterns only, no brand assets copied): iLovePDF, Smallpdf, Adobe Acrobat Online, pdf24 +
Linear/Stripe/Notion principles. Adopted: near-white canvas with white surfaces, ONE saturated accent reserved
for actions/progress, category filter over a flat icon+title+description directory, oversized primary CTA,
hairline progress feedback, accordion option panels, single type family with few weights, 4/8 spacing grid.
Original identity kept: teal `#0f766e` brand (not iLovePDF red), own stroke icons, dark theme, "runs on your
machine" as the trust story instead of marketing.

## Tokens (`:root`, mirrored in `[data-theme="dark"]`)

### Color
| Token | Light | Dark | Role |
|---|---|---|---|
| `--brand` / `--brand-strong` | #0f766e / #115e59 | #2dd4bf / #5eead4 | primary actions (runbtn, pickbtn, links), progress fill |
| `--brand-soft` | #d7f0ee / #123b38 | hover chips, dragover highlight |
| `--accent` | #d97706 / #fbbf24 | single secondary accent (workspace markers) |
| `--ink` / `--ink-2` / `--ink-3` | 3-step text hierarchy | h1/body/secondary |
| `--bg` / `--surface` / `--surface-2` | canvas / cards / insets |
| `--border` | #dbe4e6 — hairline everything |
| `--ok`/`--ok-soft`/`--err`/`--err-soft` | success & failure pair |
| Rule: accent color only on interactive or state-bearing elements; no gradients except the progress sweep. |

### Type
- One stack: `--sans` (system-ui) + `--mono` (ui-monospace) for machine values (sizes, timers, passwords).
- Scale `--fs-s 13 → --fs-m 15 → --fs-l 17 → --fs-xl 22 → --fs-2xl 30 → --fs-3xl 40`; weights 400/600/700/800 only.
- Hierarchy: h1 40px/30px(mobile) 800 `--ink`; h2 step-labels 13px caps 700 `--ink-3`; body 15/1.55.

### Spacing
`--sp-1…7 = 4,8,12,16,24,32,48` — every margin/padding/gap is a multiple; section rhythm `--sp-6`.

### Radii / shadows
`--r-s 8 / --r-m 12 / --r-l 16`; shadow levels exactly two: `--shadow-1` (resting), `--shadow-2` (hover/drag).
Hairline 1px borders everywhere else; dashed `--border` only for the upload dropzone.

### Component dimensions
- primary CTA (`runbtn`): 17px/800, `16px 32px` padding, full-width on mobile (touch target ≥ 44px).
- filecard thumb 120px; outcard thumb 130px; tile 130px; icon sizes 26/28/30px set.

### Motion
`transition .15s` on hover/press/drag feedback (100–250ms band); progress sweep 1.2s; all motion disabled under
`prefers-reduced-motion` (sweep frozen, no card translate).

### Breakpoints
1023 (laptop), 767 (tablet→mobile single-ish), 420 (narrow). Verified 375–2560 and zoom 125/150% with zero horizontal
scroll and zero off-screen elements.

### Interactive states
hover `--brand-soft` bg / `--brand` border; dragover = dropzone border+bg flip (`data-hot`); selection = 2px `--brand`
outline; disabled = `--surface-2` bg, `not-allowed`; focus-visible = 2px `--brand` outline offset 2 (WCAG 2.2 AA).

### Z-index
Deliberately minimal: only focus outlines and native drag images — no stacking layers, so no z-index token needed.
