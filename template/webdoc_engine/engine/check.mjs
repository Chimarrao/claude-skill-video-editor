import {createRequire} from 'module';const rq=createRequire(process.env.NODE_PATH+'/x.js');const puppeteer=rq('puppeteer-core');import path from 'path';
const HERE=path.dirname(new URL(import.meta.url).pathname);
const b=await puppeteer.launch({executablePath:process.env.CHROME,headless:true,args:['--no-sandbox','--allow-file-access-from-files','--disable-gpu']});
const p=await b.newPage();await p.setViewport({width:1280,height:720});p.on('pageerror',e=>console.log('ERR',e.message));
await p.goto('file://'+HERE+'/stage.html?ov=1');await p.waitForFunction('window.READY',{timeout:30000});
console.log((await p.evaluate('window.DROP')).join('\n'));
const ev=await p.evaluate('window.EV');const c={};ev.forEach(e=>c[e[1]]=(c[e[1]]||0)+1);console.log('EVENTOS',JSON.stringify(c));
await b.close();
