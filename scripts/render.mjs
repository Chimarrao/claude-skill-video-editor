import puppeteer from 'puppeteer-core';
import fs from 'fs';
import {existsSync} from 'node:fs';
// Chrome do sistema, no macOS ou no Linux; a variável CHROME tem prioridade
const CHROME_PATHS = [process.env.CHROME, '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'];
const chromePath = CHROME_PATHS.find((path) => path && existsSync(path));
try {
  const preview = JSON.parse(fs.readFileSync('src/scenes/preview.json', 'utf8'));
  if (preview.active)
    console.log(
      'AVISO: BROLL_PREVIEW ativa — o motor a ignora ao renderizar, mas confirme BROLL_PREVIEW=False no plan_data.py',
    );
} catch (e) {}
const OUT = process.env.OUT || '/tmp/none';
const browser = await puppeteer.launch({
  executablePath: chromePath,
  headless: 'new',
  args: [
    '--no-sandbox',
    '--disable-background-timer-throttling',
    '--disable-renderer-backgrounding',
    '--disable-backgrounding-occluded-windows',
  ],
  defaultViewport: {width: 1800, height: 1000},
});
const page = await browser.newPage();
page.on('console', m => {
  const t = m.text();
  if (m.type() === 'error' || /render|ffmpeg/i.test(t))
    console.log(new Date().toISOString(), 'C', m.type(), t.slice(0, 200));
});
page.on('pageerror', e => console.log('PAGEERR', e.message));
await page.goto('http://localhost:9000', {waitUntil: 'networkidle2'});
await new Promise(r => setTimeout(r, 25000));
const txt = await page.evaluate(() => document.body.innerText);
console.log('SETTINGS OK?', /2\.0x/.test(txt), /Video \(FFmpeg\)/.test(txt));
await page.screenshot({path: '/tmp/pp/render_before.png', clip: {x: 0, y: 0, width: 460, height: 760}});
await page.mouse.click(300, 642);
console.log(new Date().toISOString(), 'clicked render');
try {
  fs.unlinkSync('/tmp/pp/render.stop');
} catch (e) {}
const t0 = Date.now();
while (true) {
  await new Promise(r => setTimeout(r, 30000));
  const t = await page.evaluate(() => document.body.innerText.replace(/\s+/g, ' ').slice(0, 400));
  const files = fs.existsSync(OUT) ? fs.readdirSync(OUT).map(f => [f, fs.statSync(OUT + '/' + f).size]) : [];
  console.log(Math.round((Date.now() - t0) / 1000) + 's', JSON.stringify(files), '|', t.slice(0, 160));
  await page.screenshot({path: '/tmp/pp/render_now.png', clip: {x: 0, y: 0, width: 460, height: 760}}).catch(() => {});
  if (fs.existsSync('/tmp/pp/render.stop')) break;
}
await browser.close();
