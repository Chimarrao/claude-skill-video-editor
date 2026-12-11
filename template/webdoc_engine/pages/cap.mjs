// uso: node cap.mjs <url> <saida.png> [espera_s=6] [largura=1440] [altura=900]   -> screenshot da viewport + lista de textos (cap_<saida>.json com caixas)
import {createRequire} from 'module';const rq=createRequire(process.env.NODE_PATH+'/x.js');const puppeteer=rq('puppeteer-core');import fs from 'fs';
const [url,out,w=6,W=1440,H=900]=process.argv.slice(2);
const b=await puppeteer.launch({executablePath:process.env.CHROME,headless:true,args:['--no-sandbox','--disable-gpu','--font-render-hinting=none','--lang=en-US']});
const p=await b.newPage();await p.setViewport({width:+W,height:+H,deviceScaleFactor:1.333});
await p.setUserAgent('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36');
try{await p.goto(url,{waitUntil:'networkidle2',timeout:45000})}catch(e){console.log('goto',e.message)}
await new Promise(r=>setTimeout(r,(+w)*1000));
await p.screenshot({path:out});console.log('title:',await p.title());await b.close();
