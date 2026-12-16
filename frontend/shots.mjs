// Capture before/after screenshots of PageForge at multiple viewports
import { chromium } from 'playwright';
import fs from 'fs';
const path = process.argv[2]; // output dir
fs.mkdirSync(path, { recursive: true });
const base = process.argv[3] || 'http://localhost:8000';
const shots = [
  ['home-desktop-1440', 1440, 900, '#/'],
  ['home-desktop-1920', 1920, 1080, '#/'],
  ['home-laptop-1024', 1024, 800, '#/'],
  ['tool-merge-1440', 1440, 1000, '#/t/merge'],
  ['tool-ocr-1280', 1280, 900, '#/t/ocr'],
  ['mobile-390-home', 390, 844, '#/'],
  ['mobile-390-tool', 390, 844, '#/t/merge'],
  ['home-dark-1440', 1440, 900, null],
];
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
for (const [name, w, h, hash] of shots) {
  if (name === 'home-dark-1440') {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(base + '/#/');
    // click the theme toggle (last button in topnav)
    const btns = page.locator('header nav button');
    await btns.last().click();
    await page.screenshot({ path: `${path}/${name}.png` });
    continue;
  }
  await page.setViewportSize({ width: w, height: h });
  await page.goto(base + '/' + hash, { waitUntil: 'networkidle' });
  await page.screenshot({ path: `${path}/${name}.png` });
}
await browser.close();
console.log('OK', shots.length, 'screenshots ->', path);
