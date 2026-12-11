import {createRequire} from 'module';const rq=createRequire(process.env.NODE_PATH+'/x.js');const puppeteer=rq('puppeteer-core');
const b=await puppeteer.launch({executablePath:process.env.CHROME,headless:true,args:['--no-sandbox','--disable-gpu']});
for(const u of process.argv.slice(3)){const p=await b.newPage();await p.setViewport({width:1440,height:900});
await p.setUserAgent('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124.0 Safari/537.36');
try{await p.goto(u,{waitUntil:'networkidle2',timeout:45000})}catch(e){}
await new Promise(r=>setTimeout(r,+process.argv[2]*1000));
console.log('=====',u,'\n'+(await p.evaluate(()=>document.body.innerText)).slice(0,2500));await p.close()}
await b.close();
