import { chromium } from 'playwright';
(async () => {
  const browser = await chromium.launch();
  const out = [];
  for (const [w, zoom] of [[1440, 1.25], [1440, 1.5], [1920, 1.25], [1920, 1.5], [1024, 1.25], [390, 1.25]]) {
    const page = await browser.newPage({ viewport: { width: w, height: 900 } });
    await page.goto('http://localhost:8000/#/', { waitUntil: 'networkidle' });
    await page.addInitScript('');
    await page.evaluate(`document.documentElement.style.zoom='${zoom}'`);
    await page.waitForTimeout(300);
    const m = await page.evaluate(() => {
      const de = document.documentElement;
      const vw = window.innerWidth / parseFloat(getComputedStyle(de).zoom || 1);
      let overlap = 0; const seen = [];
      for (const el of document.querySelectorAll('.card, h1, .search, .privacy-line, button.runbtn')) {
        const r = el.getBoundingClientRect();
        if (r.right > (document.documentElement.clientWidth) + 1 || r.left < -1) overlap++;
      }
      return { eff_w: Math.round(vw), h_scroll: de.scrollWidth > de.clientWidth + 1, offscreen: overlap };
    });
    out.push({ w, zoom, ...m });
    await page.close();
  }
  console.table(out);
  await browser.close();
})();
