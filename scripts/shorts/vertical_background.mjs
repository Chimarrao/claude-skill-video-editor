// Fundo do canal em pé (1080x1920), com as cores e a logo do config.json do vídeo.
// uso: node vertical_background.mjs <pasta engine/ do vídeo> <saida.png>
import {createRequire} from 'module';
import path from 'path';

const load = createRequire(process.env.NODE_PATH + '/x.js');
const puppeteer = load('puppeteer-core');
const [engine, output] = process.argv.slice(2);
// O motor desenha em 1280x720 ampliado 1,5x: a mesma ampliação mantém a grade do mesmo tamanho
const [width, height, scale] = [720, 1280, 1.5];
const browser = await puppeteer.launch({executablePath: process.env.CHROME, headless: true, args: ['--no-sandbox', '--allow-file-access-from-files', '--disable-gpu']});
const page = await browser.newPage();
await page.setViewport({width, height, deviceScaleFactor: scale});
await page.goto('file://' + path.resolve(engine) + '/stage.html?bgonly=1');
await page.waitForFunction('window.READY', {timeout: 30000});
// A logo desce para baixo do conteúdo: no meio ela ficaria atrás do vídeo o tempo todo
await page.addStyleTag({content: `#stage{width:${width}px!important;height:${height}px!important}
  #tux{left:50%!important;top:auto!important;bottom:70px!important;width:380px!important;transform:translateX(-50%)}`});
await page.evaluate('document.fonts.ready');
await page.screenshot({path: output});
await browser.close();
