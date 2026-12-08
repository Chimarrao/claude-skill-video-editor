// uso: node still.mjs <pasta_saida> <t1> <t2> ...   (segundos; PNG com alpha)
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';
import path from 'path';
const [dir, ...ts] = process.argv.slice(2);
const exe = process.env.CHROME;
const opts = {browserExecutable: exe, chromiumOptions: {gl: 'swangle'}};
const serveUrl = await bundle({entryPoint: path.resolve('src/index.ts'), outDir: process.env.BUNDLE_DIR || '/tmp/rmproj/bundle'});
const composition = await selectComposition({serveUrl, id: 'Overlay', ...opts});
for (const t of ts) {
  const frame = Math.round(Number(t) * 30);
  await renderStill({composition, serveUrl, frame, output: path.join(dir, `f_${String(t).replace('.', '_')}.png`), imageFormat: 'png', ...opts});
}
console.log('ok');
