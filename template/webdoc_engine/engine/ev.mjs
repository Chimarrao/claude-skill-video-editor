import {createRequire} from 'module';const rq=createRequire(process.env.NODE_PATH+'/x.js');const puppeteer=rq('puppeteer-core');import path from 'path';import fs from 'fs';
const HERE=path.dirname(decodeURIComponent(new URL(import.meta.url).pathname));
const b=await puppeteer.launch({executablePath:process.env.CHROME,headless:true,args:['--no-sandbox','--allow-file-access-from-files','--disable-gpu']});
const p=await b.newPage();await p.goto('file://'+HERE+'/stage.html');await p.waitForFunction('window.READY');
fs.writeFileSync(HERE+'/../ev.json',JSON.stringify({dur:await p.evaluate('window.DUR'),ev:await p.evaluate('window.EV')}));await b.close();
