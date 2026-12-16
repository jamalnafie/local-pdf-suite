import { useEffect, useRef, useState } from 'react'
import type { ChangeEvent, DragEvent, ReactNode } from 'react'
import { CAT_ICON, CAT_LABEL, CATEGORIES, Icon } from './lib/icons'
import { BUILD, TOOLS, byId, type FieldDef, type ToolDef } from './lib/registry'
import {
  type JobRes, type OutInfo, type UploadInfo, MAX_UPLOAD_BYTES,
  downloadUrl, fmtBytes, getPageInfo, postForm, thumbUrl, uploadFiles, zipUrl,
} from './lib/api'

interface PoolFile extends UploadInfo { dataUrl?: string; tooBig?: boolean }
type Status = { msg: string; level: 'info' | 'ok' | 'err' }
type Result = { tool: string; ms: number; ok: boolean; msg: string; res?: JobRes; inBytes?: number }

const KIND_OK: Record<string, string[]> = {
  pdf: ['pdf'],
  image: ['jpg', 'png', 'webp', 'tiff'],
  office: ['docx', 'xlsx', 'pptx', 'txt', 'html'],
  any: ['pdf', 'jpg', 'png', 'webp', 'tiff', 'docx', 'xlsx', 'pptx', 'txt', 'html'],
}
const ACCEPT_TEXT: Record<string, string> = {
  pdf: 'PDF files', image: 'images (jpg, png, webp, tiff)',
  office: 'docx, xlsx, pptx, txt, html', any: 'PDF, images and documents',
}

// small edit distance for search suggestions
const lev = (a: string, b: string): number => {
  const dp: number[][] = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)])
  for (let j = 0; j <= b.length; j++) dp[0][j] = j
  for (let i = 1; i <= a.length; i++)
    for (let j = 1; j <= b.length; j++)
      dp[i][j] = Math.min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1))
  return dp[a.length][b.length]
}
const fuzzy = (q: string, name: string): boolean => {
  if (q.length < 2) return false
  if (name.includes(q)) return true
  return name.split(' ').some((tk) => tk.startsWith(q.slice(0, 3)) || lev(q, tk) <= 2)
}

// turn a raw backend error into: what happened / why / next step
const niceError = (raw: string): { why: string; next: string } => {
  const s = raw.toLowerCase()
  if (s.includes('size limit')) return { why: 'The file is over the 300 MB local limit.', next: 'Pick a smaller file — split it first if needed.' }
  if (s.includes('unsupported or corrupted') || s.includes('not a valid pdf') || s.includes('cannot open')) return { why: 'The file could not be read: it is not a valid PDF or it is damaged.', next: 'Run "Repair broken PDF" on it first, then try again — or pick another file.' }
  if (s.includes('password') || s.includes('encrypt')) return { why: 'The PDF is password-protected.', next: 'Remove the password first with the "Remove password" tool, then rerun.' }
  if (s.includes('expired') || s.includes('cleaned up') || s.includes('not found')) return { why: 'The session file expired — uploads are cleaned after a while.', next: 'Upload the file again; your settings stay as they are, then "Try again".' }
  if (s.includes('failed to fetch') || s.includes('network')) return { why: 'The local engine did not answer — is the backend running?', next: 'Start the engine, then click "Try again". Nothing was lost.' }
  if (s.includes('processing error')) return { why: 'The PDF engine failed while processing this file.', next: 'Your file and settings are kept: adjust one setting or select another file, then "Try again".' }
  return { why: 'The tool returned an error for this file.', next: 'Your file and settings are kept — change what looks wrong and "Try again".' }
}

function logo(): ReactNode { return <Icon n="layers" /> }

export default function App(): ReactNode {
  const [route, setRoute] = useState(location.hash.replace(/^#\/?/, ''))
  const [theme, setTheme] = useState<'light' | 'dark'>('light')
  const [taskId, setTaskId] = useState<string | null>(null)
  const [pool, setPool] = useState<PoolFile[]>([])
  const [outputs, setOutputs] = useState<OutInfo[]>([])
  const [params, setParams] = useState<Record<string, Record<string, string | boolean>>>({})
  const [selOne, setSelOne] = useState<string | null>(null)
  const [selTwo, setSelTwo] = useState<string | null>(null)
  const [manySel, setManySel] = useState<string[]>([])
  const [catFilter, setCatFilter] = useState<string[]>([])
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState<Status>({ msg: 'Ready. Upload a file to start.', level: 'info' })
  const [running, setRunning] = useState<string | null>(null)
  const [tick, setTick] = useState(0)
  const [result, setResult] = useState<Result | null>(null)
  const [wsPages, setWsPages] = useState<number | null>(null)
  const [wsOrder, setWsOrder] = useState<number[]>([])
  const [wsRot, setWsRot] = useState<Record<number, number>>({})
  const [recents, setRecents] = useState<string[]>(() => {
    try {
      const v: unknown = JSON.parse(localStorage.getItem('pf_recent') ?? '[]')
      return Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : []
    } catch { return [] }
  })
  const [hot, setHot] = useState(false) // drag hovering the upload zone
  const [runNames, setRunNames] = useState('')
  const timerRef = useRef<number | null>(null)
  const [wsWin, setWsWin] = useState(0) // page-editor window: render max 60 thumb tiles at once

  // undo / redo for reversible UI actions (remove, reorder, rotate, select)
  type Snap = { pool: PoolFile[]; selOne: string | null; selTwo: string | null; manySel: string[]; wsOrder: number[]; wsRot: Record<number, number> }
  const histRef = useRef<{ past: Snap[]; future: Snap[] }>({ past: [], future: [] })
  const snap = (): Snap => ({ pool, selOne, selTwo, manySel, wsOrder, wsRot })
  const applySnap = (s: Snap) => { setPool(s.pool); setSelOne(s.selOne); setSelTwo(s.selTwo); setManySel(s.manySel); setWsOrder(s.wsOrder); setWsRot(s.wsRot) }
  const pushHist = () => { histRef.current.past.push(snap()); histRef.current.future = []; if (histRef.current.past.length > 40) histRef.current.past.shift() }
  const undoAct = () => {
    const p = histRef.current.past.pop()
    if (!p) { setStatus({ msg: 'Nothing to undo.', level: 'info' }); return }
    histRef.current.future.push(snap()); applySnap(p)
    setStatus({ msg: 'Undid the last change — Undo again or Redo.', level: 'ok' })
  }
  const redoAct = () => {
    const f = histRef.current.future.pop()
    if (!f) { setStatus({ msg: 'Nothing to redo.', level: 'info' }); return }
    histRef.current.past.push(snap()); applySnap(f)
    setStatus({ msg: 'Redid the last change.', level: 'ok' })
  }

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
  }, [theme])
  useEffect(() => {
    const f = () => setRoute(location.hash.replace(/^#\/?/, ''))
    window.addEventListener('hashchange', f)
    return () => window.removeEventListener('hashchange', f)
  }, [])

  const tool = byId(route.startsWith('t/') ? route.slice(2) : '')
  const home = !route.startsWith('t/') || !tool

  // remember recently used tools (localStorage)
  useEffect(() => {
    if (!tool) return
    const r = [tool.id, ...recents.filter((x) => x !== tool.id)].slice(0, 8)
    setRecents(r)
    try { localStorage.setItem('pf_recent', JSON.stringify(r)) } catch { /* private mode */ }
  }, [tool?.id])

  // keyboard shortcuts: Ctrl+Z undo, Ctrl+Shift+Z / Ctrl+Y redo
  const kbRef = useRef<(e: KeyboardEvent) => void>(() => {})
  kbRef.current = (e: KeyboardEvent) => {
    if (running) return
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') { e.preventDefault(); (e.shiftKey ? redoAct : undoAct)() }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') { e.preventDefault(); redoAct() }
  }
  useEffect(() => {
    const f = (e: KeyboardEvent) => kbRef.current(e)
    window.addEventListener('keydown', f)
    return () => window.removeEventListener('keydown', f)
  }, [])

  // ---------------- upload ----------------
  const readPreview = async (f: File): Promise<string> => {
    if (!/^image\//.test(f.type)) return ''
    const rd = new FileReader()
    const url = await new Promise<string>((res, rej) => { rd.onload = () => res(String(rd.result)); rd.onerror = () => rej(new Error('preview')); rd.readAsDataURL(f) })
    return url
  }

  const upload = (list: File[]) => {
    if (!list.length || running) return
    setStatus({ msg: `Uploading ${list.length} file(s)…`, level: 'info' })
    const oversize = list.filter((f) => f.size > MAX_UPLOAD_BYTES)
    if (oversize.length) {
      setStatus({ msg: `${oversize.map((f) => f.name).join(', ')}: over the ${MAX_UPLOAD_BYTES / 1048576} MB limit`, level: 'err' })
      return
    }
    void Promise.all(list.map(async (f) => ({ f, preview: await readPreview(f) }))).then(async (pairs) => {
      try {
        const j = await uploadFiles(list, taskId)
        setTaskId(j.task_id)
        const added: PoolFile[] = j.files.map((u) => {
          const pair = pairs.find((x) => x.f.name === u.name)
          return { ...u, dataUrl: pair?.preview || undefined, tooBig: u.size > MAX_UPLOAD_BYTES }
        })
        setPool((prev) => [...prev, ...added])
        setStatus({ msg: `Uploaded ${added.map((a) => a.name).join(', ')}`, level: 'ok' })
      } catch (e) {
        setStatus({ msg: `Upload failed: ${String(e)}`, level: 'err' })
      }
    })
  }
  const onFileInput = (e: ChangeEvent<HTMLInputElement>) => upload(Array.from(e.currentTarget.files ?? []))
  const onDrop = (e: DragEvent<HTMLElement>) => { e.preventDefault(); setHot(false); upload(Array.from(e.dataTransfer.files)) }

  const removeFile = (fid: string) => {
    pushHist()
    setPool((prev) => prev.filter((f) => f.file_id !== fid))
    if (selOne === fid) setSelOne(null)
    if (selTwo === fid) setSelTwo(null)
    setManySel((prev) => prev.filter((x) => x !== fid))
    setStatus({ msg: 'File removed from the session. Undo (or Ctrl+Z) brings it back.', level: 'info' })
  }

  // ---------------- run ----------------
  const imgB64 = (name: string): string => {
    const f = pool.find((x) => x.name === name)
    return ((f?.dataUrl ?? '') as string).split(',')[1] ?? ''
  }
  const paramValue = (t: ToolDef, key: string, def: string | number | boolean): string => {
    const p = params[t.id]?.[key]
    return p !== undefined ? String(p) : String(def)
  }

  const stopTimer = () => {
    if (timerRef.current !== null) { window.clearInterval(timerRef.current); timerRef.current = null }
  }

  const finish = (t: ToolDef, ms: number, res: JobRes | null, err: string | null, inBytes = 0) => {
    stopTimer()
    setRunning(null)
    if (err) {
      setResult({ tool: t.label, ms, ok: false, msg: err })
      setStatus({ msg: `${t.label} failed — see the error card.`, level: 'err' })
      return
    }
    if (res?.outputs?.length) setOutputs((prev) => [...prev, ...res.outputs as OutInfo[]])
    setResult({ tool: t.label, ms, ok: true, msg: '', res: res ?? undefined, inBytes: inBytes || undefined })
    setStatus({ msg: `${t.label} finished in ${ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`}.`, level: 'ok' })
  }

  const runTool = (t: ToolDef) => {
    if (running) { setStatus({ msg: 'Already processing — one job at a time.', level: 'err' }); return }
    const ids: string[] =
      t.files === 'many' ? manySel.map((id) => (pool.find((f) => f.file_id === id))?.file_id ?? '').filter(Boolean)
        : t.files === 'two' ? [selOne ?? '', selTwo ?? '']
          : [selOne ?? '']
    if (t.id !== 'workspace' && t.files === 'one' && !ids[0]) { setStatus({ msg: 'Select a file first.', level: 'err' }); return }
    if (t.files === 'two' && (!ids[0] || !ids[1] || ids[0] === ids[1])) { setStatus({ msg: 'Select a main file and a different second file.', level: 'err' }); return }

    for (const id of ids) {
      const f = pool.find((x) => x.file_id === id)
      if (!f || f.tooBig) { setStatus({ msg: 'Selected file is over the size limit.', level: 'err' }); return }
      if (!KIND_OK[t.accept].includes(f.kind ?? '')) {
        setStatus({ msg: `"${t.label}" works on ${ACCEPT_TEXT[t.accept]} — "${f.name}" is not one.`, level: 'err' })
        return
      }
    }
    if (t.files === 'many' && ids.length < (t.id === 'merge' ? 2 : 1)) { setStatus({ msg: 'Tick at least two files (order = your clicks).', level: 'err' }); return }
    if (t.fields.some((x) => x.key === '__img')) {
      const pick = params[t.id]?.__img
      if (!pick || !imgB64(String(pick))) { setStatus({ msg: 'Pick one of your uploaded images in the settings first.', level: 'err' }); return }
    }

    const p: Record<string, string> = Object.fromEntries(t.fields.map((x) => [x.key, paramValue(t, x.key, x.def)]))
    const inBytes = ids.reduce((n, id) => n + (pool.find((x) => x.file_id === id)?.size ?? 0), 0)
    setTick(0)
    setRunning(t.label)
    setRunNames(ids.map((id) => pool.find((x) => x.file_id === id)?.name ?? '').filter(Boolean).join(' · '))
    timerRef.current = window.setInterval(() => setTick((x) => x + 1), 250)
    const t0 = performance.now()

    if (t.id === 'metadata') {
      void getPageInfo(ids[0]).then((info) => finish(t, Math.round(performance.now() - t0), { report: info }, null, inBytes))
        .catch((e: unknown) => finish(t, 0, null, String(e), inBytes))
      return
    }
    let path = t.path
    let body: Record<string, string>
    if (t.id === 'workspace') {
      if (!wsOrder.length || !selOne) { stopTimer(); setRunning(null); setStatus({ msg: 'Load the pages first, edit the order, then apply.', level: 'err' }); return }
      body = { task_id: taskId ?? '', file: selOne, spec: JSON.stringify(wsOrder.map((orig, slot) => ({ page: orig, rotation: wsRot[slot] ?? 0 }))) }
      path = '/workspace-apply'
    } else {
      const built = (BUILD[t.id] ?? (() => ({ path: t.path, body: {} as Record<string, string> })))(ids, p, imgB64)
      path = built.path
      body = { ...built.body, task_id: taskId ?? '' }
      if (t.files === 'one' && !('file' in body)) body.file = ids[0]
      if (t.files === 'two' && !('sources' in body)) { body.a = ids[0]; body.b = ids[1] }
    }
    void postForm(path, body).then((res) => finish(t, Math.round(performance.now() - t0), res, null, inBytes))
      .catch((e: unknown) => finish(t, 0, null, String(e), inBytes))
  }

  const loadPages = () => {
    if (!selOne) { setStatus({ msg: 'Select a PDF first.', level: 'err' }); return }
    pushHist()
    setWsWin(0)
    void getPageInfo(selOne).then((info) => {
      const n = Number(info.pages ?? 0)
      setWsPages(n); setWsOrder(Array.from({ length: n }, (_, i) => i)); setWsRot({})
      setStatus({ msg: `${n} pages loaded — drag tiles to reorder, ⟳ rotates a page, then apply.`, level: 'ok' })
    }).catch((e: unknown) => setStatus({ msg: `Could not load pages: ${String(e)}`, level: 'err' }))
  }

  // reorder drag handlers (files for merge; tiles for workspace)
  const dragStart = (id: string) => (e: DragEvent<HTMLElement>) => { e.dataTransfer.setData('text/plain', id); e.dataTransfer.effectAllowed = 'move' }
  const dropReorder = <T,>(list: T[], getId: (x: T) => string, setList: (l: T[]) => void) => (e: DragEvent<HTMLElement>) => {
    e.preventDefault()
    const moved = e.dataTransfer.getData('text/plain')
    const target = getId(e.currentTarget as never as T)
    if (!moved || moved === target) return
    const arr = list.filter((x) => getId(x) !== moved)
    const at = arr.findIndex((x) => getId(x) === target)
    const item = list.find((x) => getId(x) === moved)
    if (item === undefined || at < 0) return
    pushHist()
    arr.splice(at, 0, item)
    setList(arr)
  }

  // ---------------- derived UI data ----------------
  const visibleTools = TOOLS.filter((t) => {
    const q = query.trim().toLowerCase()
    return (!q || `${t.label} ${t.desc} ${CAT_LABEL[t.cat]}`.toLowerCase().includes(q)) &&
      (catFilter.length === 0 || catFilter.includes(t.cat))
  })
  const suggestTools = home && query.trim() && visibleTools.length === 0
    ? TOOLS.filter((t) => fuzzy(query.trim().toLowerCase(), t.label.toLowerCase())).slice(0, 3)
    : []
  const recentTools = recents.map((id) => byId(id)).filter((t): t is ToolDef => !!t)
  const related = tool
    ? [
        ...TOOLS.filter((t) => t.cat === tool.cat && t.id !== tool.id),
        ...TOOLS.filter((t) => t.cat !== tool.cat && t.id !== tool.id && ['merge', 'split', 'optimize'].includes(t.id)),
      ].slice(0, 6)
    : []

  // ---------------- render helpers ----------------
  const navBtn = (cat: string) => (
    <button key={cat} aria-pressed={catFilter.includes(cat)}
      aria-label={`Filter category ${CAT_LABEL[cat]}`}
      onClick={() => setCatFilter((prev) => prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat])}>
      <Icon n={CAT_ICON[cat]} />{' '}{CAT_LABEL[cat]}
    </button>
  )

  const toolCard = (t: ToolDef) => (
    <button className="card" key={t.id} onClick={() => { window.location.hash = `t/${t.id}` }}>
      <span className="ti" key="i"><Icon n={t.icon} /></span>
      <strong key="s">{t.label}</strong>
      <span className="desc" key="d">{t.desc}</span>
    </button>
  )

  const filecard = (f: PoolFile) => {
    const t = tool
    const isSel = t ? (t.files === 'many' ? manySel.includes(f.file_id) : t.files === 'two' ? (f.file_id === selOne || f.file_id === selTwo) : f.file_id === selOne) : false
    return (
      <div key={f.file_id} className="filecard" data-sel={isSel ? 'true' : undefined} draggable={t?.files === 'many'}
        onDragStart={dragStart(f.file_id)}
        onDragOver={(e) => e.preventDefault()}
        onDrop={dropReorder(manySel.map((id) => ({ id })), (x) => x.id, (l) => setManySel(l.map((y) => y.id)))}>
        <img alt={`Preview of ${f.name}`} className="thumb" loading="lazy"
          src={f.kind === 'pdf' ? thumbUrl(f.file_id) : (f.dataUrl ?? '')} />
        <span className="nm">{f.name}</span>
        <span className="meta">{fmtBytes(f.size)} · {f.kind ?? 'file'}</span>
        {isSel && <span className="meta">selected{t?.files === 'two' && f.file_id === selTwo ? ' (second file)' : ''}</span>}
        {f.tooBig && <span className="bad">over size limit</span>}
        {t && (t.files === 'many'
          ? <button className="lnk" aria-label={`Include ${f.name}`} aria-pressed={manySel.includes(f.file_id)}
            onClick={() => setManySel((prev) => prev.includes(f.file_id) ? prev.filter((x) => x !== f.file_id) : [...prev, f.file_id])}>{manySel.includes(f.file_id) ? '✓ included' : 'include'}</button>
          : <button className="lnk" aria-label={`Select ${f.name}`} aria-pressed={f.file_id === selOne}
            onClick={() => setSelOne(f.file_id)}>{f.file_id === selOne ? '✓ selected' : 'select'}</button>)}
        {t?.files === 'two' && <button className="lnk" aria-label={`Set ${f.name} as second file`} aria-pressed={f.file_id === selTwo}
          onClick={() => setSelTwo(f.file_id)}>second file</button>}
        <button className="fileremove" aria-label={`Remove ${f.name}`} onClick={() => removeFile(f.file_id)}>×remove</button>
      </div>
    )
  }

  const configField = (t: ToolDef, x: FieldDef) => (
    <label key={x.key} className={`field${x.key === 'password' || x.key === 'owner_password' ? ' pw' : ''}`}>
      <span>{x.label}</span>
      {x.type === 'select'
        ? <select aria-label={x.label} onChange={(e) => setParams((prev) => ({ ...prev, [t.id]: { ...(prev[t.id] ?? {}), [x.key]: e.currentTarget.value } }))}>
            {x.key === '__img'
              ? pool.filter((f) => ['jpg', 'png'].includes(f.kind ?? '')).map((f) => <option key={f.file_id} value={f.name}>{f.name}</option>)
              : (x.options ?? []).map((o) => <option key={o} value={o}>{o}</option>)}
          </select>
        : x.type === 'check'
          ? <input type="checkbox" aria-label={x.label} checked={params[t.id]?.[x.key] === true}
            onChange={(e) => setParams((prev) => ({ ...prev, [t.id]: { ...(prev[t.id] ?? {}), [x.key]: e.currentTarget.checked } }))} />
          : <input type={x.type === 'pw' ? 'password' : x.type === 'num' ? 'number' : 'text'} aria-label={x.label}
            value={paramValue(t, x.key, x.def)}
            onChange={(e) => setParams((prev) => ({ ...prev, [t.id]: { ...(prev[t.id] ?? {}), [x.key]: e.currentTarget.value } }))} />}
      {x.hint && <span className="hint">{x.hint}</span>}
    </label>
  )

  const uploadZone = (t: ToolDef) => (
    <div className="upload-zone" data-hot={hot ? 'true' : undefined}
      onDragEnter={(e) => { e.preventDefault(); setHot(true) }}
      onDragOver={(e) => e.preventDefault()}
      onDragLeave={() => setHot(false)}
      onDrop={onDrop}
      aria-label={`Drag ${ACCEPT_TEXT[t.accept]} here`}>
      <h3>{t.files === 'many' ? 'Drag and drop your files' : t.files === 'two' ? 'Drag and drop two files' : 'Drag and drop your file'}</h3>
      <p>Files never leave this machine. {t.accept === 'pdf' ? 'PDF files only, up to 300 MB.' : `Supported: ${ACCEPT_TEXT[t.accept]}, up to 300 MB.`}</p>
      <label className="pickbtn">
        <input type="file" multiple aria-label="Select files from your computer" onChange={onFileInput} />
        Select from your computer
      </label>
    </div>
  )

  const progressBlock = running ? (
    <div className="progress" key="prog">
      <div className="bar" key="b" aria-hidden="true" />
      <p className="what" key="w">{`${running} · ${runNames}`}</p>
      <span className="timer" key="t">{`${(tick / 4).toFixed(1)}s · local engine — no upload, no cloud`}</span>
    </div>
  ) : null

  const resultBlock = result ? (
    <section className={`result ${result.ok ? 'ok' : 'bad'}`} key="res" aria-live="polite">
      <h2 key="h">
        {result.ok ? <Icon n="dl" /> : <Icon n="shield" />}
        {result.ok ? `${result.tool} finished` : `${result.tool} failed`}
      </h2>
      {result.ok
        ? <p key="d">{`Done in ${result.ms < 1000 ? `${result.ms} ms` : `${(result.ms / 1000).toFixed(1)} s`} · ${result.res?.outputs?.length ?? 0} output file(s)`}</p>
        : <>
          {(() => {
            const nx = niceError(result.msg)
            return <>
              <p key="e" className="why">{nx.why}</p>
              <p key="n" className="next">Next: <b>{nx.next}</b></p>
              <p key="raw" className="raw">{result.msg.slice(0, 200)}</p>
            </>
          })()}
        </>}
      {result.ok && result.inBytes && result.res?.outputs?.length === 1 ? (() => {
        const out = (result.res as JobRes).outputs![0]
        const pct = Math.round((1 - out.size / (result.inBytes as number)) * 100)
        return <p key="sz" className="size-delta">{`${fmtBytes(result.inBytes as number)} → ${fmtBytes(out.size)}${pct !== 0 ? ` · ${pct > 0 ? `${pct}% smaller` : `${-pct}% larger`}` : ' · same size'}`}</p>
      })() : null}
      {result.res?.text !== undefined && <pre className="report" key="txt">{String(result.res.text).slice(0, 1200)}</pre>}
      {result.res?.report !== undefined && Object.keys(result.res.report).length > 0 && (
        <dl className="rep" key="rep">
          {Object.entries(result.res.report).map(([k, v]) => (
            <div key={k}><dt>{k}</dt><dd>{typeof v === 'object' ? JSON.stringify(v) : String(v)}</dd></div>
          ))}
        </dl>
      )}
      {result.res?.note !== undefined && <p key="note" className="next">{String(result.res.note)}</p>}
      {(result.res?.pages !== undefined || result.res?.count !== undefined) && (result.res?.report === undefined || Object.keys(result.res.report).length === 0) && (
        <p key="pg" className="next">{`${result.res.pages ?? result.res.count ?? ''} page(s) in the output.`}</p>)}
      {(result.res?.outputs ?? []).length > 0 && (
        <div className="outlist" key="outs">
          {(result.res?.outputs ?? []).map((o) => (
            <div className="outcard" key={o.out_id}>
              {o.name.endsWith('.pdf')
                ? <img alt={`Result ${o.name}`} loading="lazy" src={thumbUrl(o.out_id)} />
                : <span key="ic" className="meta">text/office output</span>}
              <span className="nm">{o.name}</span>
              <span className="meta">{fmtBytes(o.size)}</span>
              <a className="dlbtn" href={downloadUrl(o)} download={o.name}>Download {o.name}</a>
            </div>
          ))}
        </div>
      )}
      <div className="prow" key="acts">
        {outputs.length > 1 && <a className="lnk" href={zipUrl(outputs)} download="pageforge-results.zip">Download all as ZIP</a>}
        <button className="lnk" onClick={() => tool && runTool(tool)}>{result.ok ? 'Run again' : 'Try again'}</button>
        <a className="lnk" href="#">All tools</a>
      </div>
    </section>
  ) : null

  const workspaceBlock = tool?.id === 'workspace' && wsPages !== null && wsOrder.length > 0 ? (
    <section key="ws" aria-label="Page order editor">
      <h2 className="status info" key="lbl">
        {`${wsOrder.length} page(s)${wsOrder.length > 60 ? ` — showing ${wsWin + 1}–${Math.min(wsWin + 60, wsOrder.length)} (paginated for performance); drag tiles to reorder, ⟳ rotates, then apply.` : ' — drag tiles to reorder, ⟳ rotates a page, then apply.'}`}
      </h2>
      <div className="pageedit" key="strip">
        {wsOrder.slice(wsWin, wsWin + 60).map((orig, k) => {
          const slot = wsWin + k
          return (
          <div className="pagetile" key={slot} draggable
            onDragStart={(e) => e.dataTransfer.setData('text/plain', String(slot))}
            onDragOver={(e) => e.preventDefault()}
            onDrop={dropReorder(wsOrder.map((o, i) => ({ o, i })), (x) => String(x.i), (l) => setWsOrder(l.map((y) => y.o)))}>
            <span className="n" key="n">#{slot + 1}</span>
            <img alt={`Page ${orig + 1}`} key="i" className={slot in wsRot ? `rot-${wsRot[slot]}` : undefined}
              src={thumbUrl(selOne ?? '', orig)} loading="lazy"
              style={{ transform: `rotate(${wsRot[slot] ?? 0}deg)` }} />
            <button className="rot" aria-label={`Rotate page ${orig + 1} by 90 degrees`}
              onClick={() => { pushHist(); setWsRot((prev) => ({ ...prev, [slot]: ((prev[slot] ?? 0) + 90) % 360 }))}}>⟳</button>
          </div>
          )
        })}
      </div>
      {wsOrder.length > 60 && (
        <div className="pagerow" key="pgnav">
          <button className="lnk" key="prev" disabled={wsWin === 0} onClick={() => setWsWin(Math.max(0, wsWin - 60))}>‹ Previous pages</button>
          <button className="lnk" key="next" disabled={wsWin + 60 >= wsOrder.length} onClick={() => setWsWin(wsWin + 60)}>› Next pages</button>
        </div>
      )}
    </section>
  ) : null

  const asideBlock = tool ? (
    <aside className="aside" key="side" aria-label="Related tools and tips">
      <section key="rel" aria-label="Related tools">
        <h2 key="h">Related tools</h2>
        <ul key="ul">
          {related.map((t) => (
            <li key={t.id}><Icon n={t.icon} />{' '}<a href={`#/t/${t.id}`}>{t.label}</a></li>
          ))}
        </ul>
      </section>
      <section key="tip">
        <h2 key="h2">How settings work</h2>
        <p className="tip" key="p">Every setting has a sensible default. Open "Advanced settings" only when you need exact control over position, resolution or format.</p>
      </section>
      <section key="loc">
        <h2 key="h3">Local first</h2>
        <p className="tip" key="p3">Uploads, outputs and history stay inside this machine — you can disconnect your internet and everything keeps working.</p>
      </section>
    </aside>
  ) : null

  // ---------------- pages ----------------
  const pageTitle = home ? 'PageForge — Local PDF Suite' : `${tool.label} — PageForge`
  useEffect(() => { document.title = pageTitle }, [pageTitle])

  return (
    <div className="wrap" key="root">
      <button className="skip-link" key="skip" aria-label="Skip to main content"
        onClick={() => document.getElementById('main')?.scrollIntoView()}>Skip to content</button>
      <header className="topbar" key="hdr">
        <a className="logo" href="#" aria-label="PageForge home">
          {logo()}<span key="nm">PageForge</span>
        </a>
        <nav className="topnav" key="nav" aria-label="Tool categories">
          {CATEGORIES.map((c) => navBtn(c))}
          <button className="iconbtn" aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
            onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')}>{theme === 'light' ? 'Dark' : 'Light'}</button>
        </nav>
      </header>

      <main className="content" id="main" key="content">
      {home && (
        <>
          <section className="titleband" key="title">
            <h1 key="h">Your PDF toolbox — everything runs on this machine</h1>
            <p key="lead">{`${TOOLS.length} tools: organize, compress, convert, edit, secure and OCR your files. No uploads, no cloud, nothing installed.`}</p>
          </section>
          {recentTools.length > 0 && (
            <section className="recent" key="rec" aria-label="Recently used tools">
              <h2 key="h2">Recently used</h2>
              {recentTools.map((t) => (
                <button className="recentbtn" key={t.id} onClick={() => { window.location.hash = `t/${t.id}` }}>
                  <Icon n={t.icon} />{t.label}
                </button>
              ))}
            </section>
          )}
          <div className="catalog-head" key="cathead">
            <h2 key="h2">{visibleTools.length === TOOLS.length ? 'All tools' : `${visibleTools.length} matching tools`}</h2>
            <input className="search" key="q" type="search" aria-label="Search the tool catalog"
              value={query} onChange={(e) => setQuery(e.currentTarget.value)} />
            {catFilter.length > 0 && <span key="cf" className="meta">{`filtered: ${catFilter.map((c) => CAT_LABEL[c]).join(' · ')}`}</span>}
          </div>
          {suggestTools.length > 0 && (
            <div className="nosuggest" key="ns">
              <span key="t">{`No tool matches "${query.trim()}" — did you mean:`}</span>
              {suggestTools.map((t) => (
                <button className="recentbtn" key={t.id} onClick={() => { window.location.hash = `t/${t.id}` }}>
                  <Icon n={t.icon} />{t.label}
                </button>
              ))}
            </div>
          )}
          {CATEGORIES.map((c) => {
            const list = visibleTools.filter((t) => t.cat === c)
            return list.length > 0 ? (
              <section className="catgroup" key={c} aria-label={`${CAT_LABEL[c]} tools`}>
                <h2 key="h"><Icon n={CAT_ICON[c]} />{' '}{CAT_LABEL[c]} <span className="cnt" key="cnt">· {list.length} {list.length === 1 ? 'tool' : 'tools'}</span></h2>
                <div className="cards" key="g">{list.map(toolCard)}</div>
              </section>
            ) : null
          })}
          <div className="privacy-line" key="priv">
            <span key="i"><Icon n="lock" /></span>
            <p key="p">Every operation runs locally. Your files never leave this machine.</p>
          </div>
        </>
      )}

      {tool && (
        <div className="workspace" key="ws-root">
          <div className="main" key="maincol">
            <nav className="crumb" key="crumb" aria-label="Breadcrumb">
              <a key="h" href="#">All tools</a>
              <span key="c"><Icon n={CAT_ICON[tool.cat]} />{' '}{CAT_LABEL[tool.cat]}</span>
            </nav>
            <section className="tool-head" key="head">
              <h1 key="h">{tool.label}</h1>
              <p key="p">{tool.desc}</p>
              <p className="fmt" key="f">Works on <b key="b">{ACCEPT_TEXT[tool.accept]}</b> · up to {MAX_UPLOAD_BYTES / 1048576} MB · {tool.files === 'many' ? 'multiple files, drag to reorder' : tool.files === 'two' ? 'two files' : 'one file'}</p>
            </section>

            <section className="step" key="s1">
              <h2 key="h21"><span className="dot" key="d1">1</span>{pool.length ? 'Your files' : 'Upload your files'}</h2>
              {uploadZone(tool)}
              {pool.length > 0 && <div className="filepool" key="fp" aria-label="Uploaded files">{pool.map(filecard)}</div>}
            </section>

            {tool.fields.length > 0 && (
              <section className="step" key="s2">
                <h2 key="h22"><span className="dot" key="d2">2</span>Settings</h2>
                {tool.fields.filter((x) => !x.adv).length > 0 && <div className="config" key="cfg">{tool.fields.filter((x) => !x.adv).map((x) => configField(tool, x))}</div>}
                {tool.fields.some((x) => x.adv) && (
                  <details className="advsettings" key="adv">
                    <summary>Advanced settings</summary>
                    <div className="config">{tool.fields.filter((x) => x.adv).map((x) => configField(tool, x))}</div>
                  </details>
                )}
              </section>
            )}

            {workspaceBlock}

            <section className="step" key="s3">
              <h2 key="h23"><span className="dot" key="d3">3</span>{tool.id === 'workspace' ? 'Apply' : 'Process'}</h2>
              <div className="runbar" key="rb">
                <button className="runbtn" key="go"
                  onClick={() => tool?.id === 'workspace' ? (wsPages === null ? loadPages() : runTool(tool)) : runTool(tool)}>
                  {tool.id === 'workspace'
                    ? (wsPages === null ? 'Load pages' : 'Apply page order')
                    : `Process — ${tool.label}`}
                </button>
                {tool.files === 'many' && (
                  <>
                    <button className="lnk" key="sa" onClick={() => { pushHist(); setManySel(pool.map((f) => f.file_id)) }}>Select all ({pool.length})</button>
                    <button className="lnk" key="sd" onClick={() => { pushHist(); setManySel([]) }}>Deselect all</button>
                  </>
                )}
                <button className="lnk" key="uz" onClick={() => undoAct()}>Undo (Ctrl+Z)</button>
                <button className="lnk" key="rz" onClick={() => redoAct()}>Redo (Ctrl+Shift+Z)</button>
                {tool.id === 'workspace' && wsPages !== null && (
                  <button className="lnk" key="reset" onClick={() => loadPages()}>Reset page order</button>
                )}
              </div>
              {progressBlock}
              {resultBlock}
            </section>
          </div>
          {asideBlock}
        </div>
      )}

      <div className="status" key="stat" role="status" aria-live="polite">{status.msg}</div>
      </main>
      <footer key="foot">
        <span className="brandline" key="bl">{logo()} PageForge — Local PDF Suite</span>
        <span key="eng">Engines: PyMuPDF · pikepdf · pdf2docx · Tesseract · all local</span>
        <a key="docs" href="/docs">API docs</a>
        <a key="hist" href="/history">History</a>
      </footer>
    </div>
  )
}
