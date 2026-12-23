import {createRequire} from 'module';const rq=createRequire(process.env.NODE_PATH+'/x.js');const puppeteer=rq('puppeteer-core');import path from 'path';import fs from 'fs';
const HERE=path.dirname(decodeURIComponent(new URL(import.meta.url).pathname));
const b=await puppeteer.launch({executablePath:process.env.CHROME,headless:true,args:['--no-sandbox','--allow-file-access-from-files','--disable-gpu']});
const p=await b.newPage();await p.setViewport({width:1280,height:720,deviceScaleFactor:1.5});
await p.goto('file://'+HERE+'/stage.html?bgonly=1');await p.waitForFunction('window.READY');await p.evaluate('document.fonts.ready');
await p.screenshot({path:HERE+'/../fundo_'+JSON.parse(fs.readFileSync(HERE+'/../projeto.json')).slug+'.png'});await b.close();
