// uso: node render_all.mjs <outDir> [tamChunk=300] [conc=3] [orcamento_s=0]  (orçamento: não inicia chunk novo após N s; o shell da VM mata o que passa de ~180 s)   — renderiza só as faixas ativas (ranges.json), em pedaços retomáveis
import {bundle} from '@remotion/bundler';
import {renderMedia, selectComposition} from '@remotion/renderer';
import fs from 'fs'; import path from 'path';
const [outDir, sz='300', conc='3', budget='0'] = process.argv.slice(2);
const T0 = Date.now();
fs.mkdirSync(outDir, {recursive: true});
const ranges = JSON.parse(fs.readFileSync('ranges.json'));
const opts = {browserExecutable: process.env.CHROME, chromiumOptions: {gl: 'swangle'}};
const serveUrl = await bundle({entryPoint: path.resolve('src/index.ts'), outDir: '/tmp/rmproj/bundle'});
const composition = await selectComposition({serveUrl, id: 'Overlay', ...opts});
const last = composition.durationInFrames - 1;
for (const [ra, rb0] of ranges) {
  const rb = Math.min(rb0, last);
  for (let a = ra; a <= rb; a += Number(sz)) {
    const b = Math.min(a + Number(sz) - 1, rb);
    const f = path.join(outDir, `seg_${String(a).padStart(6, '0')}_${String(b).padStart(6, '0')}.mov`);
    if (fs.existsSync(f + '.done')) continue;
    if (Number(budget) && (Date.now() - T0) / 1000 > Number(budget)) { console.log('BUDGET'); process.exit(0); }
    await renderMedia({composition, serveUrl, codec: 'prores', proResProfile: '4444', pixelFormat: 'yuva444p10le', imageFormat: 'png', muted: true, outputLocation: f, frameRange: [a, b], concurrency: Number(conc), ...opts});
    fs.writeFileSync(f + '.done', '');
    console.log('ok', a, b, new Date().toISOString());
  }
}
console.log('ALL DONE');
