// uso: node rwin.mjs <worker> <nworkers> <budget_s>  -> ../ov/wNNN.mov (janelas do plan.json, alpha)
import {createRequire} from 'module';const rq=createRequire(process.env.NODE_PATH+'/x.js');const puppeteer=rq('puppeteer-core');
import {spawn} from 'child_process';import fs from 'fs';import path from 'path';
const HERE=path.dirname(decodeURIComponent(new URL(import.meta.url).pathname));const PD=HERE+'/../ov';fs.mkdirSync(PD,{recursive:true});
const PL=JSON.parse(fs.readFileSync(HERE+'/../plan.json'));
const [w,nw,budget]=process.argv.slice(2).map(Number);const SC=+(process.env.SC||1.5);const T0=Date.now();
const b=await puppeteer.launch({executablePath:process.env.CHROME,headless:true,args:['--no-sandbox','--allow-file-access-from-files','--disable-gpu','--font-render-hinting=none']});
const p=await b.newPage();await p.setViewport({width:1280,height:720,deviceScaleFactor:SC});
await p.goto('file://'+HERE+'/stage.html?ov=1');await p.waitForFunction('window.READY',{timeout:30000});await p.evaluate('document.fonts.ready');
let done=0;
for(let k=w;k<PL.windows.length;k+=nw){
  const W=PL.windows[k];const out=`${PD}/w${String(k).padStart(3,'0')}.mov`;if(fs.existsSync(out))continue;
  if((Date.now()-T0)/1000>budget-(+process.env.EST||20))break;
  const tmp=out+'.tmp.mov';const a=Math.round(W.s*30),z=Math.round(W.e*30);
  const ff=spawn('ffmpeg',['-y','-v','error','-f','image2pipe','-framerate','30','-c:v','png','-i','-','-c:v','prores_ks','-profile:v','4444','-pix_fmt','yuva444p10le','-alpha_bits','16','-vendor','apl0','-threads','2','-qscale:v','9',tmp],{stdio:['pipe','inherit','inherit']});
  for(let i=a;i<z;i++){await p.evaluate(t=>window.__seek(t),i/30);const buf=await p.screenshot({type:'png',omitBackground:true});if(!ff.stdin.write(buf))await new Promise(r=>ff.stdin.once('drain',r));}
  ff.stdin.end();await new Promise(r=>ff.on('close',r));fs.renameSync(tmp,out);done++;console.log('w'+w,'janela',k,'ok',Math.round((Date.now()-T0)/1000)+'s');
}
await b.close();console.log('w'+w,'fim',done);
