// Quadros do fundo do canal com a chamada de versão embaixo da moldura (usado pelo frame_recording.py). Uso: frame_recording.mjs <pasta> <quadros por segundo> <quadros> <programa> <linha 1> <linha 2>
import {createRequire} from 'module';const rq=createRequire(process.env.NODE_PATH+'/x.js');const puppeteer=rq('puppeteer-core');import path from 'path';import fs from 'fs';
const HERE=path.dirname(decodeURIComponent(new URL(import.meta.url).pathname)),[folder,fps,count,...texts]=process.argv.slice(2);
// o palco do vídeo, sem a cena: só fundo, fontes e gsap
const stage=path.join(HERE,'stage_moldura.html');fs.writeFileSync(stage,fs.readFileSync(HERE+'/stage.html','utf8').replace(/<script src="(data|logos_medidas|scene)\.js"><\/script>/g,''));
const b=await puppeteer.launch({executablePath:process.env.CHROME,headless:true,args:['--no-sandbox','--allow-file-access-from-files','--disable-gpu']});
try{const p=await b.newPage();await p.setViewport({width:1280,height:720,deviceScaleFactor:1.5});await p.goto('file://'+stage);
 const right=await p.evaluate(async([program,title,detail])=>{document.querySelector('#av').style.display='none';const hud=document.querySelector('#hud');hud.style.zIndex=9; /* acima da vinheta, que escureceria a chamada */const add=(css,parts)=>{const d=document.createElement('div');d.style.cssText='position:absolute;white-space:nowrap;'+css;parts.forEach(([t,c])=>{const s=document.createElement('div');s.textContent=t;s.style.cssText=c;d.appendChild(s)});hud.appendChild(d);return d};
  const plate=add(`left:141px;top:612px;height:84px;padding:0 24px;border-radius:8px;background:${window.ESTILO.destaque};color:#101010;font:700 48px/82px JBM,monospace`,[[program,'']]);
  await Promise.all([...document.fonts].map(f=>f.load().catch(()=>0)));
  const text=add(`left:${141+plate.offsetWidth+26}px;top:615px`,[[title,'font:800 31px/1.25 Inter,sans-serif;color:#fff'],[detail,'font:500 25px/1.4 Inter,sans-serif;color:#d3dce0']]);
  window.tl=gsap.timeline({paused:true});tl.fromTo(plate,{clipPath:'inset(0 100% 0 0)'},{clipPath:'inset(0 0% 0 0)',duration:.4,ease:'power2.out'},.3).fromTo(text,{opacity:0,x:-24},{opacity:1,x:0,duration:.35,ease:'power2.out'},.65);return text.offsetLeft+text.offsetWidth},texts);
 if(right>1120){console.error(`chamada larga demais (${Math.round(right)} de 1120): passaria atrás do avatar`);process.exitCode=1}
 else for(let i=0;i<+count;i++){await p.evaluate(t=>{window.tl.time(t);return 1},i/+fps);await p.screenshot({path:path.join(folder,String(i).padStart(3,'0')+'.png')})}
}finally{await b.close();fs.rmSync(stage,{force:true})}
