// Desenha as transições quadro a quadro e grava um .mp4 de cada uma.
// uso: node rtrans.mjs <lista.json>    lista: {fps, colors, items: [{kind, frames, before, after, output}]}
import {createRequire} from 'module';
import {spawn} from 'child_process';
import fs from 'fs';
import path from 'path';

const load = createRequire(process.env.NODE_PATH + '/x.js');
const puppeteer = load('puppeteer-core');
const here = path.dirname(decodeURIComponent(new URL(import.meta.url).pathname));
const {fps, colors, items} = JSON.parse(fs.readFileSync(process.argv[2]));
const browser = await puppeteer.launch({executablePath: process.env.CHROME, headless: true, args: ['--no-sandbox', '--disable-gpu', '--force-color-profile=srgb']});
const page = await browser.newPage();
await page.addScriptTag({content: fs.readFileSync(here + '/transitions.js', 'utf8')});
const picture = (file) => 'data:image/png;base64,' + fs.readFileSync(file).toString('base64');
for (const item of items) {
  await page.evaluate(async (before, after) => {
    const open = async (source) => { const image = new Image(); image.src = source; await image.decode(); return image; };
    window.pair = [await open(before), await open(after)];
    window.canvas = Object.assign(document.createElement('canvas'), {width: window.pair[0].width, height: window.pair[0].height});
  }, picture(item.before), picture(item.after));
  const partial = item.output + '.part.mp4';
  // O RGB volta para YUV pela mesma matriz da extração: a transição emenda no vídeo sem mudar de cor
  const encoder = spawn('ffmpeg', ['-y', '-v', 'error', '-f', 'image2pipe', '-framerate', String(fps), '-c:v', 'png', '-i', '-',
    '-vf', 'scale=out_color_matrix=bt709:out_range=tv:flags=bicubic+accurate_rnd+full_chroma_int+full_chroma_inp,format=yuv420p', '-c:v', 'libx264', '-preset', 'medium', '-crf', '12',
    '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv', partial], {stdio: ['pipe', 'inherit', 'inherit']});
  for (let frame = 0; frame < item.frames; frame++) {
    const image = await page.evaluate((kind, p, colors) => {
      const {width, height} = window.canvas;
      window.drawTransition(window.canvas.getContext('2d'), kind, ...window.pair, p, width, height, colors);
      return window.canvas.toDataURL('image/png').split(',')[1];
    }, item.kind, (frame + 1) / (item.frames + 1), colors);
    if (!encoder.stdin.write(Buffer.from(image, 'base64'))) await new Promise((done) => encoder.stdin.once('drain', done));
  }
  encoder.stdin.end();
  const code = await new Promise((done) => encoder.on('close', done));
  if (code !== 0) { console.error('ffmpeg falhou em', item.output); process.exit(1); }
  fs.renameSync(partial, item.output);
}
await browser.close();
