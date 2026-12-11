import {createRequire} from 'module';const rq=createRequire(process.env.NODE_PATH+'/x.js');const puppeteer=rq('puppeteer-core');
const b=await puppeteer.launch({executablePath:process.env.CHROME,headless:true,args:['--no-sandbox','--disable-gpu']});
const p=await b.newPage();await p.setViewport({width:1440,height:900});
await p.setUserAgent('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124.0 Safari/537.36');
try{await p.goto(process.argv[2],{waitUntil:'networkidle2',timeout:45000})}catch(e){}
await new Promise(r=>setTimeout(r,+(process.argv[3]||10)*1000));
console.log(JSON.stringify(await p.evaluate(()=>[...document.querySelectorAll('a')].map(a=>a.href+' | '+a.textContent.trim().slice(0,60))),null,0));await b.close();
