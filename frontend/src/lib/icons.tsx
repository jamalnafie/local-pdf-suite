// PageForge icon set — inline SVG, 24x24, stroke style. No emoji anywhere.
import type { ReactElement } from 'react'

const P: Record<string, string> = {
  merge: 'M4 5h7v14H4zM13 9h7v10h-7zM6.5 16.5h4M15.5 19h3',
  split: 'M4 4h10v16H4zM17 7h4M17 12h4M17 17h4M16 4v16',
  extract: 'M4 4h16v16H4zM9 4v16M15 4v16M10 12h4',
  remove: 'M4 4h16v16H4zM7 12h10M12 7v10',
  reverse: 'M4 7h10l-3-3M4 7l3 3M20 17H10l3-3M20 17l-3-3',
  duplicate: 'M8 3h12v12H8zM4 8v12h12M11 9h6M14 6v6',
  rotate: 'M20 12a8 8 0 1 1-3.5 6M16.5 21l-3.7 1M16.3 17l3.7-1M4 12a8 8 0 0 1 8-8M12 2l2 2-2 2',
  layers: 'M12 3l9 5-9 5-9-5zM3 13l9 5 9-5M3 18l9 5 9-5',
  compress: 'M12 2v8M9 7l3 3 3-3M12 22v-8M9 17l3-3 3 3M4 12h16',
  repair: 'M12 3a9 9 0 0 1 9 9M12 3l-3 3M12 3l3 3M4.5 7a9 9 0 0 0-.5 5h15a9 9 0 0 0-4-7.5M20 15l-3 3M20 15l3 3',
  image: 'M3 4h18v16H3zM3 15l6-6 4 4 4-3 4 4M9 8h.01',
  doc: 'M6 2h9l4 4v16H6zM15 2v4l4 4M9 12h7M9 16h7',
  swap: 'M4 7h12l-3-3M16 7l-3 3M20 17H8l3-3M8 17l3 3',
  text: 'M6 4h12M12 4v16M9 20h6M4 4l2 16',
  stamp: 'M4 20h16M8 4l8 8M6 16l8-8M13 3h6l2 3-2 3h-6z',
  shapes: 'M8 4a4 4 0 1 1 0 8 4 4 0 0 1 0-8M14 14h8v8h-8zM4 20L10 14',
  highlight: 'M4 6h12M4 10h12M4 14h16v4H4zM18 4l3 3',
  signature: 'M3 18c3-8 5-8 6-4s2 4 3 0 2-6 4-6M3 21h18',
  number: 'M4 5h9M4 9h6M4 13h9M4 17h6M17 14v6l2-1',
  watermark: 'M4 18L20 6M6 6h4M18 18h-4M10 2l10 10M4 12l8 8',
  redact: 'M4 6h16v5H4zM4 15h16v5H4zM8 8h8M8 17h8',
  tag: 'M4 4h9l7 8-7 8H4zM10 12h.01',
  info: 'M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20M12 10v8M12 7h.01',
  lock: 'M7 11V7a5 5 0 0 1 10 0v4M5 11h14v9H5zM12 14v3',
  unlock: 'M7 11V7a5 5 0 0 1 9 1M5 11h14v9H5zM12 14v3',
  scan: 'M3 4v16M21 4v16M3 8h6M3 12h9M3 16h5M14 14h6',
  search: 'M11 4a7 7 0 1 1 0 14 7 7 0 0 1 0-14M16 16l5 5',
  diff: 'M4 4h7v16H4zM13 4h7v16h-7M7 8h1M7 12h3M16 10h1M16 14h3',
  crop: 'M6 2v20M18 2v20M2 6h20M2 18h20',
  archive: 'M4 4h16v5H4zM4 9h16v11H4zM10 12h4M12 9v11',
  compare: 'M9 4v16M15 4v16M4 8h3M4 12h3M4 16h3M17 8h3M17 12h3M17 16h3',
  shield: 'M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5zM9 12l2 2 4-4',
  drop: 'M12 3c4 6 7 9 7 12a7 7 0 1 1-14 0c0-3 3-6 7-12',
  file: 'M6 2h8l4 4v16H6zM14 2v4l4 4',
  dl: 'M12 3v12M7 10l5 5 5-5M4 20h16',
  up: 'M12 21V9M7 14l5-5 5 5M4 4h16',
  home: 'M3 11l9-8 9 8M6 10v11h12V10',
}

export function Icon({ n, cls }: { n: string; cls?: string }): ReactElement {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" role="img" aria-hidden="true"
      className={cls}>
      <path d={P[n] ?? P.file} />
    </svg>
  )
}

export const CATEGORIES = ['organize', 'optimize', 'convert-to', 'convert-from', 'edit', 'security', 'ocr'] as const

export const CAT_LABEL: Record<string, string> = {
  'organize': 'Organize PDF',
  'optimize': 'Optimize PDF',
  'convert-to': 'Convert to PDF',
  'convert-from': 'Convert from PDF',
  'edit': 'Edit PDF',
  'security': 'PDF Security',
  'ocr': 'OCR & Advanced',
}

export const CAT_ICON: Record<string, string> = {
  'organize': 'layers', 'optimize': 'compress', 'convert-to': 'swap',
  'convert-from': 'doc', 'edit': 'text', 'security': 'lock', 'ocr': 'scan',
}
