import {createRequire} from 'module';const rq=createRequire(process.env.NODE_PATH+'/x.js');const puppeteer=rq('puppeteer-core');import path from 'path';const HERE=path.dirname(decodeURIComponent(new URL(import.meta.url).pathname));
const ts=process.argv.slice(2).map(Number);
const b=await puppeteer.launch({executablePath:process.env.CHROME,headless:true,args:['--no-sandbox','--allow-file-access-from-files','--disable-gpu','--font-render-hinting=none']});
const p=await b.newPage();await p.setViewport({width:1280,height:720});
p.on('console',m=>console.log('C:',m.text()));p.on('pageerror',e=>console.log('ERR',e.message));
await p.goto('file://'+HERE+'/stage.html');await p.waitForFunction('window.READY',{timeout:20000});await p.evaluate('document.fonts.ready');
for(const t of ts){await p.evaluate(t=>window.__seek(t),t);await p.screenshot({path:HERE+'/../sheets/still_'+String(Math.round(t*10)).padStart(5,'0')+'.jpg',type:'jpeg',quality:85});}
await b.close();
