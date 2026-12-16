// Tool registry — data contract to the FastAPI backend. One entry per real endpoint.
import { parsePages } from './api'

export type FieldDef = { key: string; label: string; type: 'text' | 'num' | 'select' | 'check' | 'pw'; def: string | number | boolean; options?: string[]; hint?: string; adv?: boolean }
export interface ToolDef {
  id: string; path: string; label: string; desc: string; cat: string; icon: string
  files: 'one' | 'two' | 'many'; accept: 'pdf' | 'image' | 'office' | 'any'; fields: FieldDef[]
}

const RGB: Record<string, number[]> = { red: [255, 0, 0], green: [0, 180, 0], blue: [0, 0, 255], black: [0, 0, 0] }

// per-tool request builders: (selected file ids, params, image b64 lookup) -> {path, body}
export const BUILD: Record<string, (ids: string[], p: Record<string, string>, img: (name: string) => string) => { path: string; body: Record<string, string> }> = {
  merge: (ids) => ({ path: '/merge', body: { files: ids.join(',') } }),
  split: (_, p) => ({ path: '/split', body: { mode: p.mode, ranges: p.ranges } }),
  extract: (_, p) => ({ path: '/extract', body: { pages: p.pages } }),
  remove: (_, p) => ({ path: '/remove', body: { pages: p.pages } }),
  reverse: () => ({ path: '/reverse', body: {} }),
  duplicate: (_, p) => ({ path: '/duplicate', body: { page: String(Math.max(0, Number(p.page) - 1)), times: p.times } }),
  rotate: (_, p) => ({ path: '/rotate', body: { pages: p.pages, delta: p.delta } }),
  'organize-multi': (ids, p) => {
    const src = JSON.stringify([
      { file: ids[0], pages: parsePages(p.pagesA).map((k) => ({ page: k })) },
      { file: ids[1], pages: parsePages(p.pagesB).map((k) => ({ page: k })) },
    ])
    return { path: '/organize-multi', body: { sources: src } }
  },
  optimize: (_, p) => ({ path: '/optimize', body: { level: p.level, strip_metadata: p.strip_metadata } }),
  repair: () => ({ path: '/repair', body: {} }),
  'to-pdf': (ids, p) => ({ path: '/to-pdf', body: { files: ids.join(','), page_size: p.page_size, orientation: p.orientation, margin_px: p.margin_px, fit: p.fit } }),
  'office-to-pdf': () => ({ path: '/office-to-pdf', body: {} }),
  'from-pdf': (_, p) => ({ path: '/from-pdf', body: { mode: p.mode, fmt: p.fmt, dpi: p.dpi } }),
  'edit/text': (_, p) => ({ path: '/edit/text', body: { items: JSON.stringify([{ page: 0, x: Number(p.x), y: Number(p.y), text: p.text, size_px: Number(p.size_px) }]) } }),
  'edit/image': (_, p, img) => ({ path: '/edit/image', body: { items: JSON.stringify([{ page: 0, x: Number(p.x), y: Number(p.y), w: Number(p.w), h: Number(p.h), img_b64: img(p.__img) }]) } }),
  'edit/shapes': (_, p) => ({
    path: '/edit/shapes',
    body: { items: JSON.stringify([{ page: 0, kind: p.kind, x: Number(p.x), y: Number(p.y), w: Number(p.w), h: Number(p.h), stroke: RGB[p.color] ?? [255, 0, 0] }]) },
  }),
  'edit/annotations': (_, p) => ({ path: '/edit/annotations', body: { items: JSON.stringify([{ page: 0, kind: p.kind, x: Number(p.x), y: Number(p.y), w: Number(p.w), h: Number(p.h) }]) } }),
  'edit/signature': (_, p, img) => ({ path: '/edit/signature', body: { items: JSON.stringify([{ page: 0, x: Number(p.x), y: Number(p.y), w: Number(p.w), h: Number(p.h), img_b64: img(p.__img) }]) } }),
  'edit/page-numbers': (_, p) => ({ path: '/edit/page-numbers', body: { position: p.position, start: p.start, format: p.format } }),
  'edit/watermark': (_, p) => ({ path: '/edit/watermark', body: { text: p.text, opacity: p.opacity, position: p.position, rotation: p.rotation, font_size_px: p.font_size_px, pages: p.pages, tile: p.tile } }),
  'edit/redact': (_, p) => ({ path: '/edit/redact', body: { items: JSON.stringify([{ page: 0, x: Number(p.x), y: Number(p.y), w: Number(p.w), h: Number(p.h) }]) } }),
  'edit/metadata': (_, p) => {
    const f: Record<string, string> = {}
    if (p.title) f.title = p.title
    if (p.author) f.author = p.author
    return { path: '/edit/metadata', body: { fields: JSON.stringify(f) } }
  },
  protect: (_, p) => {
    const b: Record<string, string> = { password: p.password }
    if (p.owner_password) b.owner_password = p.owner_password
    return { path: '/protect', body: b }
  },
  unlock: (_, p) => ({ path: '/unlock', body: { password: p.password } }),
  ocr: (_, p) => ({ path: '/ocr', body: { langs: p.langs, dpi: p.dpi, max_pages: p.max_pages } }),
  searchable: (_, p) => ({ path: '/searchable', body: { langs: p.langs, dpi: p.dpi } }),
  compare: () => ({ path: '/compare', body: {} }),
  crop: (_, p) => ({ path: '/crop', body: { crop: JSON.stringify({ left: Number(p.left), top: Number(p.top), right: Number(p.right), bottom: Number(p.bottom) }) } }),
  pdfa: () => ({ path: '/pdfa', body: {} }),
}

function F(key: string, label: string, type: FieldDef['type'], def: string | number | boolean, extra?: { options?: string[]; hint?: string; adv?: boolean }): FieldDef {
  return { key, label, type, def, options: extra?.options, hint: extra?.hint, adv: extra?.adv }
}
function T(id: string, path: string, label: string, desc: string, cat: string, icon: string, files: 'one' | 'two' | 'many', accept: ToolDef['accept'], fields: FieldDef[]): ToolDef {
  return { id, path, label, desc, cat, icon, files, accept, fields }
}

export const TOOLS: ToolDef[] = [
  T('merge', '/merge', 'Merge PDFs', 'Combine your chosen PDFs into one file, in the order you arrange them.', 'organize', 'merge', 'many', 'pdf', []),
  T('split', '/split', 'Split PDF', 'Cut one PDF into several files by ranges or page by page.', 'organize', 'split', 'one', 'pdf', [
    F('mode', 'Split mode', 'select', 'ranges', { options: ['ranges', 'individual'], hint: 'ranges = one file per group · individual = one file per page' }),
    F('ranges', 'Ranges', 'text', '1-2;3-4', { adv: true, hint: 'semicolon-separated, e.g. 1-2;3-4 (used in ranges mode)' }),
  ]),
  T('extract', '/extract', 'Extract pages', 'Keep only the pages you choose, as a new PDF.', 'organize', 'extract', 'one', 'pdf', [
    F('pages', 'Pages', 'text', '1-3', { hint: 'comma-separated, e.g. 1,3-5' }),
  ]),
  T('remove', '/remove', 'Remove pages', 'Delete the pages you list from the document.', 'organize', 'remove', 'one', 'pdf', [
    F('pages', 'Pages to delete', 'text', '5-8', { hint: 'comma-separated, e.g. 1,3-5' }),
  ]),
  T('reverse', '/reverse', 'Reverse page order', 'Flip the entire page order of the document.', 'organize', 'reverse', 'one', 'pdf', []),
  T('duplicate', '/duplicate', 'Duplicate page', 'Repeat one page several times in the document.', 'organize', 'duplicate', 'one', 'pdf', [
    F('page', 'Page (1 = first)', 'num', 1),
    F('times', 'Extra copies', 'num', 2, { adv: true, hint: 'number of additional copies inserted after that page' }),
  ]),
  T('rotate', '/rotate', 'Rotate pages', 'Rotate the chosen pages by 90°, 180° or 270°.', 'organize', 'rotate', 'one', 'pdf', [
    F('pages', 'Pages', 'text', '2', { hint: 'comma-separated, e.g. 1,3-5' }),
    F('delta', 'Angle', 'select', '90', { options: ['90', '180', '270'] }),
  ]),
  T('workspace', '/workspace-apply', 'Organize pages', 'Visual editor: drag page thumbnails to reorder, rotate each page, then apply.', 'organize', 'layers', 'one', 'pdf', []),
  T('organize-multi', '/organize-multi', 'Recombine from 2 PDFs', 'Pick specific pages from two documents into a new one.', 'organize', 'diff', 'two', 'pdf', [
    F('pagesA', 'Pages from first file', 'text', '1', { hint: 'comma-separated, e.g. 1,3-5' }),
    F('pagesB', 'Pages from second file', 'text', '2', { hint: 'comma-separated, e.g. 1,3-5' }),
  ]),
  T('optimize', '/optimize', 'Compress PDF', 'Rebuild the PDF smaller; optionally strip metadata.', 'optimize', 'compress', 'one', 'pdf', [
    F('level', 'Compression level', 'select', 'balanced', { options: ['light', 'balanced', 'high'] }),
    F('strip_metadata', 'Strip metadata', 'check', false),
  ]),
  T('repair', '/repair', 'Repair broken PDF', 'Rebuild a corrupted or damaged PDF.', 'optimize', 'repair', 'one', 'pdf', []),
  T('to-pdf', '/to-pdf', 'Images to PDF', 'Turn your chosen images (jpg, png, webp, tiff) into one PDF.', 'convert-to', 'image', 'many', 'image', [
    F('page_size', 'Page size', 'select', 'a4', { options: ['a4', 'fit'], hint: 'fit = one page per image size' }),
    F('orientation', 'Orientation', 'select', 'auto', { options: ['auto', 'landscape', 'portrait'] }),
    F('fit', 'Image fit', 'select', 'contain', { adv: true, options: ['contain', 'cover', 'stretch'] }),
    F('margin_px', 'Margin (px)', 'num', 24, { adv: true }),
  ]),
  T('office-to-pdf', '/office-to-pdf', 'Office / text / HTML to PDF', 'Convert docx, xlsx, pptx, txt and html files to PDF.', 'convert-to', 'doc', 'one', 'office', []),
  T('from-pdf', '/from-pdf', 'PDF to images / Word / Excel / text', 'Export PDF pages as images, or extract text, tables and slides.', 'convert-from', 'swap', 'one', 'pdf', [
    F('mode', 'Output target', 'select', 'images', { options: ['images', 'txt', 'docx', 'xlsx', 'pptx', 'extract_images'] }),
    F('fmt', 'Image format', 'select', 'png', { adv: true, options: ['png', 'jpeg'], hint: 'used when target = images' }),
    F('dpi', 'Resolution (DPI)', 'num', 150, { adv: true, hint: 'used when target = images' }),
  ]),
  T('metadata', '/metadata', 'PDF info', 'Show pages, size and embedded metadata. Read-only — no file needed.', 'convert-from', 'info', 'one', 'pdf', []),
  T('edit/text', '/edit/text', 'Add text', 'Write text at a chosen position on the first page.', 'edit', 'text', 'one', 'pdf', [
    F('text', 'Text', 'text', 'CONFIDENTIAL'),
    F('size_px', 'Size (px)', 'num', 24, { adv: true }),
    F('x', 'X (from left)', 'num', 72, { adv: true }),
    F('y', 'Y (from bottom)', 'num', 700, { adv: true }),
  ]),
  T('edit/image', '/edit/image', 'Add image', 'Stamp one of your uploaded images onto the first page.', 'edit', 'stamp', 'one', 'pdf', [
    F('__img', 'Image from your uploads', 'select', '', { options: [] }),
    F('x', 'X', 'num', 80, { adv: true }), F('y', 'Y', 'num', 120, { adv: true }), F('w', 'Width', 'num', 200, { adv: true }), F('h', 'Height', 'num', 150, { adv: true }),
  ]),
  T('edit/shapes', '/edit/shapes', 'Add shapes', 'Draw rectangles, ellipses or lines in a chosen color.', 'edit', 'shapes', 'one', 'pdf', [
    F('kind', 'Shape', 'select', 'rect', { options: ['rect', 'ellipse', 'line'] }),
    F('x', 'X', 'num', 80, { adv: true }), F('y', 'Y', 'num', 120, { adv: true }), F('w', 'Width', 'num', 200, { adv: true }), F('h', 'Height', 'num', 120, { adv: true }),
    F('color', 'Color', 'select', 'red', { options: ['red', 'green', 'blue', 'black'] }),
  ]),
  T('edit/annotations', '/edit/annotations', 'Highlight / underline', 'Add real PDF annotations over an area.', 'edit', 'highlight', 'one', 'pdf', [
    F('kind', 'Annotation', 'select', 'highlight', { options: ['highlight', 'underline', 'strikethrough'] }),
    F('x', 'X', 'num', 80, { adv: true }), F('y', 'Y', 'num', 120, { adv: true }), F('w', 'Width', 'num', 300, { adv: true }), F('h', 'Height', 'num', 30, { adv: true }),
  ]),
  T('edit/signature', '/edit/signature', 'Signature', 'Place an image as a visual signature (not a certified one).', 'edit', 'signature', 'one', 'pdf', [
    F('__img', 'Signature image', 'select', '', { options: [] }),
    F('x', 'X', 'num', 300, { adv: true }), F('y', 'Y', 'num', 80, { adv: true }), F('w', 'Width', 'num', 200, { adv: true }), F('h', 'Height', 'num', 100, { adv: true }),
  ]),
  T('edit/page-numbers', '/edit/page-numbers', 'Add page numbers', 'Number every page with a format you choose.', 'edit', 'number', 'one', 'pdf', [
    F('position', 'Position', 'select', 'bottom-center', { options: ['bottom-center', 'bottom-right', 'bottom-left', 'top-center'] }),
    F('start', 'First number', 'num', 1, { adv: true }),
    F('format', 'Format', 'text', '{n} / {total}', { adv: true, hint: '{n} = page number, {total} = page count' }),
  ]),
  T('edit/watermark', '/edit/watermark', 'Watermark', 'Stamp text over pages with position, opacity and rotation.', 'edit', 'watermark', 'one', 'pdf', [
    F('text', 'Watermark text', 'text', 'CONFIDENTIAL'),
    F('opacity', 'Opacity', 'num', 0.3, { adv: true, hint: '0 = invisible, 1 = solid' }),
    F('position', 'Position', 'select', 'center', { options: ['center', 'top-left', 'top-right', 'bottom-left', 'bottom-right', 'top-center', 'bottom-center'] }),
    F('rotation', 'Rotation (deg)', 'num', -45, { adv: true }),
    F('font_size_px', 'Size (px)', 'num', 48, { adv: true }),
    F('pages', 'Pages', 'text', 'all', { hint: 'all, or e.g. 1,3-5' }),
    F('tile', 'Repeat as pattern', 'check', false, { adv: true }),
  ]),
  T('edit/redact', '/edit/redact', 'Redact area', 'Permanently destroy content in a rectangle (not just cover it).', 'edit', 'redact', 'one', 'pdf', [
    F('x', 'X', 'num', 90, { adv: true }), F('y', 'Y', 'num', 90, { adv: true }), F('w', 'Width', 'num', 400, { adv: true }), F('h', 'Height', 'num', 40, { adv: true }),
  ]),
  T('edit/metadata', '/edit/metadata', 'Set metadata', 'Change title, author and other document metadata.', 'edit', 'tag', 'one', 'pdf', [
    F('title', 'Title', 'text', 'My document'),
    F('author', 'Author', 'text', ''),
  ]),
  T('protect', '/protect', 'Encrypt PDF', 'Require a password to open the file (type it, it stays hidden).', 'security', 'lock', 'one', 'pdf', [
    F('password', 'Password', 'pw', ''),
    F('owner_password', 'Owner password (optional)', 'pw', '', { adv: true }),
  ]),
  T('unlock', '/unlock', 'Remove password', 'Strip the password from a PDF you own.', 'security', 'unlock', 'one', 'pdf', [
    F('password', 'Password', 'pw', ''),
  ]),
  T('ocr', '/ocr', 'OCR scanned PDF', 'Read text out of a scan with local Tesseract — nothing is sent to the cloud.', 'ocr', 'scan', 'one', 'pdf', [
    F('langs', 'Language', 'text', 'eng', { hint: 'e.g. eng, fra, deu, spa — combine with + (eng+fra)' }),
    F('dpi', 'Render DPI', 'num', 300, { adv: true }),
    F('max_pages', 'Max pages', 'num', 20, { adv: true }),
  ]),
  T('searchable', '/searchable', 'Make searchable', 'OCR a hidden text layer into a scanned PDF so it becomes selectable.', 'ocr', 'search', 'one', 'pdf', [
    F('langs', 'Language', 'text', 'eng', { hint: 'e.g. eng, fra, deu, spa — combine with + (eng+fra)' }),
    F('dpi', 'Render DPI', 'num', 200, { adv: true }),
  ]),
  T('compare', '/compare', 'Compare two PDFs', 'Textual diff report between two documents.', 'ocr', 'compare', 'two', 'pdf', []),
  T('crop', '/crop', 'Crop margins', 'Trim page margins by a chosen amount on each side.', 'ocr', 'crop', 'one', 'pdf', [
    F('left', 'Left', 'num', 36, { adv: true }), F('top', 'Top', 'num', 36, { adv: true }), F('right', 'Right', 'num', 36, { adv: true }), F('bottom', 'Bottom', 'num', 36, { adv: true }),
  ]),
  T('pdfa', '/pdfa', 'Convert to PDF/A', 'Produce an archive-compliant PDF for long-term storage.', 'ocr', 'archive', 'one', 'pdf', []),
]

export const byId = (id: string): ToolDef | undefined => TOOLS.find((t) => t.id === id)
