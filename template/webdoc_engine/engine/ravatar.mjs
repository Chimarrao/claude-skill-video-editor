import {createRequire} from 'module';const rq=createRequire(process.env.NODE_PATH+'/x.js');const puppeteer=rq('puppeteer-core');
import {spawn} from 'child_process';import path from 'path';import fs from 'fs';
const HERE=path.dirname(decodeURIComponent(new URL(import.meta.url).pathname));
const b=await puppeteer.launch({executablePath:process.env.CHROME,headless:true,args:['--no-sandbox','--allow-file-access-from-files','--disable-gpu']});
const p=await b.newPage();await p.setViewport({width:1280,height:720,deviceScaleFactor:1.5});
await p.goto('file://'+HERE+'/stage.html?avonly=1');await p.waitForFunction('window.READY');await p.evaluate('document.fonts.ready');
const out=HERE+'/../ov/avatar_loop.mov';const ff=spawn('ffmpeg',['-y','-v','error','-f','image2pipe','-framerate','30','-c:v','png','-i','-','-c:v','prores_ks','-profile:v','4444','-pix_fmt','yuva444p10le','-alpha_bits','16','-vendor','apl0',out],{stdio:['pipe','inherit','inherit']});
for(let i=0;i<300;i++){await p.evaluate(t=>window.__seek(t),i/30);const buf=await p.screenshot({type:'png',omitBackground:true});if(!ff.stdin.write(buf))await new Promise(r=>ff.stdin.once('drain',r));}
ff.stdin.end();await new Promise(r=>ff.on('close',r));await b.close();
