// Captura uma página web INTEIRA numa imagem longa (para a peça `WebPage` do motor de animação).
// Uso: node capture_page.mjs <url> <saida.png> [--width 1280] [--max 7000] [--dark] [--wait 2500] [--scale 1.5]
// Saída: <saida>.png (largura = width*scale) + <saida>.json {url, title, css_width, css_height, scale, final_url, marks}
// - Navegador: CHROME=/caminho/do/chrome (padrão: Google Chrome do macOS); sem o puppeteer-core no PATH use NODE_PATH.
// - Rola a página aos poucos (dispara imagens preguiçosas), esconde banners de cookies/popups óbvios e converte
//   cabeçalhos fixos/sticky em estáticos (senão o cabeçalho se repete no meio da imagem longa).
// - `--max` limita a altura em px CSS (páginas infinitas: GitHub com README enorme, feeds); o motor só precisa do trecho mostrado.
// - `--find "texto1|texto2"` devolve em `marks` a caixa (x,y,w,h em px CSS) onde cada texto aparece, para destacar na animação.
import puppeteer from 'puppeteer-core';
import fs from 'fs';
import {existsSync} from 'node:fs';
// Chrome do sistema, no macOS ou no Linux; a variável CHROME tem prioridade
const CHROME_PATHS = [process.env.CHROME, '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'];
const chromePath = CHROME_PATHS.find((path) => path && existsSync(path));

const args = process.argv.slice(2);
const url = args[0];
const out = args[1];
if (!url || !out) {
  console.error('uso: node capture_page.mjs <url> <saida.png> [--width 1280] [--max 7000] [--dark] [--wait 2500] [--scale 1.5] [--find "a|b"]');
  process.exit(2);
}
const opt = (n, d) => {
  const i = args.indexOf('--' + n);
  return i >= 0 ? args[i + 1] : d;
};
const W = +opt('width', 1280);
const MAX = +opt('max', 7000);
const WAIT = +opt('wait', 2500);
const SCALE = +opt('scale', 1.5);
const DARK = args.includes('--dark');
const FIND = (opt('find', '') || '').split('|').filter(Boolean);
const chrome = chromePath;

const browser = await puppeteer.launch({
  executablePath: chrome,
  headless: 'new',
  args: ['--no-sandbox', '--hide-scrollbars', '--lang=pt-BR,en'],
  defaultViewport: {width: W, height: 800, deviceScaleFactor: SCALE},
});
try {
  const page = await browser.newPage();
  await page.setUserAgent('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36');
  await page.setExtraHTTPHeaders({'Accept-Language': 'pt-BR,pt;q=0.9,en;q=0.8'});
  if (DARK) await page.emulateMediaFeatures([{name: 'prefers-color-scheme', value: 'dark'}]);
  await page.goto(url, {waitUntil: 'networkidle2', timeout: 60000}).catch(() => {});
  await new Promise(r => setTimeout(r, WAIT));
  // cookies/popups óbvios + cabeçalhos fixos viram estáticos
  await page.evaluate(() => {
    const sel = '[id*="cookie" i],[class*="cookie" i],[id*="consent" i],[class*="consent" i],[class*="gdpr" i],[id*="onetrust" i],[class*="newsletter" i][class*="popup" i],[class*="modal" i][class*="overlay" i]';
    document.querySelectorAll(sel).forEach(e => {
      const cs = getComputedStyle(e);
      if (cs.position === 'fixed' || cs.position === 'sticky') e.remove();
    });
    // anúncios óbvios (iframes de ad, adsbygoogle, slots "advert"): a captura mostra a matéria, não a propaganda
    document
      .querySelectorAll('iframe[src*="doubleclick"],iframe[src*="googlesyndication"],ins.adsbygoogle,[id^="google_ads"],[id*="ad-slot" i],[class*="advert" i],[class*="ad-slot" i],[data-ad],[aria-label="Advertisement" i]')
      .forEach(e => e.remove());
    document.querySelectorAll('*').forEach(e => {
      const cs = getComputedStyle(e);
      if (cs.position === 'fixed' || cs.position === 'sticky') e.style.position = 'absolute';
    });
    document.documentElement.style.scrollBehavior = 'auto';
  });
  // rola até o fim (ou até MAX) para carregar imagens preguiçosas
  const total = await page.evaluate(async max => {
    const h = () => Math.max(document.body.scrollHeight, document.documentElement.scrollHeight);
    for (let y = 0; y < Math.min(h(), max); y += 500) {
      window.scrollTo(0, y);
      await new Promise(r => setTimeout(r, 120));
    }
    window.scrollTo(0, 0);
    await new Promise(r => setTimeout(r, 400));
    return h();
  }, MAX);
  const H = Math.min(total, MAX);
  const marks = {};
  for (const t of FIND) {
    marks[t] = await page.evaluate(txt => {
      const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      while (w.nextNode()) {
        const n = w.currentNode;
        const i = n.textContent.toLowerCase().indexOf(txt.toLowerCase());
        if (i < 0) continue;
        const r = document.createRange();
        r.setStart(n, i);
        r.setEnd(n, i + txt.length);
        const b = r.getBoundingClientRect();
        if (b.width > 0) return {x: Math.round(b.left + scrollX), y: Math.round(b.top + scrollY), w: Math.round(b.width), h: Math.round(b.height)};
      }
      return null;
    }, t);
  }
  const title = await page.title();
  await page.screenshot({path: out, clip: {x: 0, y: 0, width: W, height: H}, captureBeyondViewport: true});
  fs.writeFileSync(out.replace(/\.\w+$/, '') + '.json', JSON.stringify({url, final_url: page.url(), title, css_width: W, css_height: H, full_height: total, scale: SCALE, marks}, null, 1));
  console.log(`ok ${out} ${W}x${H} css (página tem ${total}px) "${title}"`);
} finally {
  await browser.close();
}
