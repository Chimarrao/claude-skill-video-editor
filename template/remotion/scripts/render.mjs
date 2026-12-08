// uso: node render.mjs <out.mov> <frameIni> <frameFim(inclusivo)> [concorrencia]   (env CHROME=chrome-headless-shell)
import {bundle} from '@remotion/bundler';
import {renderMedia, selectComposition} from '@remotion/renderer';
import path from 'path';
const [out, a, b, conc] = process.argv.slice(2);
const exe = process.env.CHROME;
const opts = {browserExecutable: exe, chromiumOptions: {gl: 'swangle'}};
const serveUrl = await bundle({entryPoint: path.resolve('src/index.ts'), outDir: process.env.BUNDLE_DIR || '/tmp/rmproj/bundle'});
const composition = await selectComposition({serveUrl, id: 'Overlay', ...opts});
await renderMedia({
  composition, serveUrl, codec: 'prores', proResProfile: '4444', pixelFormat: 'yuva444p10le', imageFormat: 'png', muted: true,
  outputLocation: out, frameRange: [Number(a), Number(b)], concurrency: Number(conc || 3), ...opts,
});
console.log('ok', out);
