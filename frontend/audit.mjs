// Programmatic UX/perf/a11y audit of PageForge -> JSON report
import { chromium } from 'playwright';
import fs from 'fs';
import path from 'path';
import zlib from 'zlib';

const out = process.argv[2]; // json out path
const base = process.argv[3] || 'http://localhost:8000';
const distDir = process.argv[4] || 'dist';

const report = { base, viewports: [], pages: [], bundle: [], axe: [] };
process.on('unhandledRejection', (e) => { console.error('ignored:', String(e).slice(0, 120)); });

// bundle sizes (raw + gzip)
for (const f of fs.readdirSync(path.join(distDir, 'assets'))) {
  if (!/\.(js|css)$/.test(f)) continue;
  const p = path.join(distDir, 'assets', f);
  const buf = fs.readFileSync(p);
  report.bundle.push({ file: f, raw_kb: +(buf.length / 1024).toFixed(1), gzip_kb: +(zlib.gzipSync(buf).length / 1024).toFixed(1) });
}

const browser = await chromium.launch();

// --- axe on home + a tool page (light + dark) ---
const axeSrc = fs.readFileSync(path.join('node_modules', 'axe-core', 'axe.min.js'), 'utf8');
for (const [label, hash, theme] of [['home-light', '#/', 'light'], ['home-dark', '#/', 'dark'], ['tool-merge', '#/t/merge', 'light'], ['tool-ocr-390', '#/t/ocr', 'light']]) {
  const page = await browser.newPage({ viewport: { width: label.includes('390') ? 390 : 1440, height: 900 } });
  await page.goto(base + '/' + hash, { waitUntil: 'networkidle' });
  if (theme === 'dark') { const b = page.locator('header nav button'); await b.last().click(); await page.waitForTimeout(200); }
  await page.addScriptTag({ content: axeSrc });
  const res = await page.evaluate(async () => {
    const r = await window.axe.run(document, { resultType: 'v3' });
    return { violations: r.violations.map(v => ({ id: v.id, impact: v.impact, nodes: v.nodes.length, target: v.nodes[0]?.target?.join(' ') })), passes: r.passes.length };
  });
  report.axe.push({ label, ...res });
  page.close();
}

// --- viewport sweep: horizontal scroll + LCP + CLS + requests ---
for (const w of [375, 390, 768, 1024, 1440, 1920, 2560]) {
  const page = await browser.newPage({ viewport: { width: w, height: 900 } });
  const reqs = []; let bytes = 0;
  page.on('response', (r) => { reqs.push(r.url()); const cl = r.headers()['content-length']; if (cl) bytes += Number(cl) });
  await page.addInitScript('window.__lcp=null;window.__cls=0;new PerformanceObserver((l)=>{for(const e of l.getEntries()){if(e.entryType==="largest-contentful-paint")window.__lcp=e.startTime;}}).observe({type:"largest-contentful-paint",buffered:true});new PerformanceObserver((l)=>{for(const e of l.getEntries())window.__cls+=e.value;}).observe({type:"layout-shift",buffered:true});');
  await page.goto(base + '/#/', { waitUntil: 'networkidle' })
  const m = await page.evaluate(() => new Promise((res) => {
    setTimeout(() => {
      res({
        h_scroll: document.documentElement.scrollWidth > window.innerWidth + 1,
        scroll_w: document.documentElement.scrollWidth,
        lcp_ms: Math.round(window.__lcp ?? (performance.getEntriesByType('largest-contentful-paint').pop()?.startTime ?? 0)),
        cls: +window.__cls.toFixed(4),
        first_tool_top: (() => { const c = document.querySelector('.card'); return c ? Math.round(c.getBoundingClientRect().top) : null })(),
      });
    }, 600);
  }));
  report.viewports.push({ w, ...m, requests: reqs.length, bytes_kb: +(bytes / 1024).toFixed(0) });
  page.close();
}
await browser.close();
fs.mkdirSync(path.dirname(out), { recursive: true });
fs.writeFileSync(out, JSON.stringify(report, null, 1));
console.log('audit ->', out);
