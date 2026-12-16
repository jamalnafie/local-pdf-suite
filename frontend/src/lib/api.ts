// HTTP layer — same-origin with the FastAPI engine; dev-on-5173 falls back to :8000.
const API: string = (() => {
  const port = location.port
  if (port && port !== '5173' && port !== '4173') return ''
  return 'http://127.0.0.1:8000'
})()

export const MAX_UPLOAD_BYTES = 300 * 1024 * 1024

export interface OutInfo { out_id: string; name: string; size: number }
export interface UploadInfo { file_id: string; name: string; size: number; kind: string | null }
export interface JobRes {
  outputs?: OutInfo[]
  text?: string
  report?: Record<string, unknown>
  note?: string
  pages?: number
  count?: number
  tables?: number
  slides?: number
}

export function apiUrl(p: string): string { return API + p }

export function thumbUrl(fileId: string, page = 0, dpi = 70): string {
  return apiUrl(`/thumb?file_id=${encodeURIComponent(fileId)}&page=${page}&dpi=${dpi}`)
}
export function downloadUrl(o: OutInfo): string {
  return apiUrl(`/download/${o.out_id}?name=${encodeURIComponent(o.name)}`)
}
export function zipUrl(outs: OutInfo[]): string {
  return apiUrl(`/zip?ids=${outs.map((o) => o.out_id).join(',')}`)
}
export function metadataUrl(fileId: string): string {
  return apiUrl(`/metadata?file=${encodeURIComponent(fileId)}`)
}

export function errMsg(r: Response): Promise<string> {
  return r.text().then((t) => {
    try {
      const j = JSON.parse(t) as { detail?: string | { msg?: string } }
      const d = j.detail
      if (typeof d === 'string') return d
      if (d && typeof d === 'object' && d.msg) return String(d.msg)
    } catch { /* not JSON */ }
    return t.slice(0, 200) || `HTTP ${r.status}`
  })
}

export async function uploadFiles(files: File[], taskId: string | null): Promise<{ task_id: string; files: UploadInfo[] }> {
  const fd = new FormData()
  if (taskId) fd.append('task_id', taskId)
  fd.append('tool', 'upload')
  for (const f of files) fd.append('files', f)
  const r = await fetch(apiUrl('/upload'), { method: 'POST', body: fd })
  if (!r.ok) throw new Error(await errMsg(r))
  return r.json()
}

export async function postForm(path: string, body: Record<string, string | number | boolean>): Promise<JobRes> {
  const fd = new FormData()
  for (const [k, v] of Object.entries(body)) if (v !== undefined) fd.append(k, String(v))
  const r = await fetch(apiUrl(path), { method: 'POST', body: fd })
  if (!r.ok) throw new Error(await errMsg(r))
  return r.json()
}

export async function getPageInfo(fileId: string): Promise<Record<string, unknown>> {
  const r = await fetch(metadataUrl(fileId))
  if (!r.ok) throw new Error(await errMsg(r))
  return r.json()
}

// client-side mirrors of backend page-syntax helpers
export function parsePages(s: string): number[] {
  const out: number[] = []
  for (const part of s.split(/[;,]/)) {
    const p = part.trim()
    if (!p) continue
    if (p.includes('-')) {
      const [a, b] = p.split('-').map((x) => parseInt(x, 10))
      if (!isNaN(a) && !isNaN(b)) for (let i = a; i <= b; i++) out.push(i - 1)
    } else {
      const n = parseInt(p, 10)
      if (!isNaN(n)) out.push(n - 1)
    }
  }
  return out
}

export function fmtBytes(n: number): string {
  if (n >= 1048576) return `${(n / 1048576).toFixed(1)} MB`
  if (n >= 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${n} B`
}
