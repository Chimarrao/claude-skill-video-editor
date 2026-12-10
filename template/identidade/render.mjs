// uso: node render.mjs <style> <scene> <saida.mp4>   (env CHROME, NODE_PATH)
import puppeteer from 'puppeteer-core';import {spawn,execFileSync} from 'child_process';import fs from 'fs';import path from 'path';
const [style,scene,out,vv]=process.argv.slice(2);const HERE=path.dirname(new URL(import.meta.url).pathname);
const fr={superlight:'/tmp/idv/frames/superlight',live:'/tmp/idv/frames/live'};
const b=await puppeteer.launch({executablePath:process.env.CHROME,headless:true,args:['--no-sandbox','--allow-file-access-from-files','--disable-gpu','--font-render-hinting=none']});
const p=await b.newPage();await p.setViewport({width:1280,height:720});
const bgn=scene==='reel'?'superlight':scene==='caption'?'live':'';
await p.goto(`file://${HERE}/stage.html?style=${style}&scene=${scene}&v=${vv||1}&render=1&mode=${process.env.MODE||''}&demo=${process.env.DEMO||''}&final=${process.env.FINAL||''}&fr=${fr[bgn]||''}`);
await p.waitForFunction('window.READY');await p.evaluate('document.fonts.ready');
const dur=await p.evaluate('window.DUR'),ev=await p.evaluate('window.EV'),aud=await p.evaluate('window.AUDIO');
const PART=process.env.T1!==undefined;const tmp=PART?out:'/tmp/idv/'+path.basename(out).replace('.mp4','_v.mp4');
const ff=spawn('ffmpeg',['-y','-v','error','-f','image2pipe','-framerate','30','-c:v','mjpeg','-i','-','-c:v','libx264','-pix_fmt','yuv420p','-crf','18','-preset','veryfast',tmp],{stdio:['pipe','inherit','inherit']});
const N=Math.round(dur*30);const I0=PART?Math.round(+process.env.T0*30):0,I1=PART?Math.round(+process.env.T1*30):N;
for(let i=I0;i<I1;i++){await p.evaluate(t=>window.__seek(t),i/30);const buf=await p.screenshot({type:'jpeg',quality:90});if(!ff.stdin.write(buf))await new Promise(r=>ff.stdin.once('drain',r));}
ff.stdin.end();await new Promise(r=>ff.on('close',r));await b.close();
if(PART){if(process.env.EVOUT)fs.writeFileSync(process.env.EVOUT,JSON.stringify({dur,ev}));console.log('parte ok',out);process.exit(0)}
// áudio: trilha de SFX SEPARADA (stem .wav, volumes baixos) + narração; o mp4 leva os dois mixados só para prévia
const sf={whoosh:['assets/sfx/whoosh.wav',.20],pop:['assets/sfx/pop.wav',.22],tick:['assets/sfx/tick.wav',.15],hit:['assets/sfx/hit.wav',.35]};
const stem=out.replace('.mp4','_sfx.wav');
{const a=['-y','-v','error','-f','lavfi','-t',String(dur),'-i','anullsrc=r=44100:cl=stereo'];const fc=[],labs=['[0:a]'];
 ev.forEach(([t,n],i)=>{const [f,v]=sf[n];a.push('-i',`${HERE}/${f}`);const ms=Math.round(t*1000);fc.push(`[${i+1}:a]aformat=sample_rates=44100:channel_layouts=stereo,adelay=${ms}|${ms},volume=${v}[s${i}]`);labs.push(`[s${i}]`)});
 fc.push(`${labs.join('')}amix=inputs=${labs.length}:normalize=0:duration=first,alimiter=limit=0.9[a]`);
 a.push('-filter_complex',fc.join(';'),'-map','[a]',stem);execFileSync('ffmpeg',a);}
const m=['-y','-v','error','-i',tmp,'-i',stem];
if(aud){m.push('-i',`${HERE}/assets/raw/${aud}`,'-filter_complex','[1:a][2:a]amix=inputs=2:normalize=0:duration=first,atrim=0:'+dur+'[a]')}
else m.push('-filter_complex','[1:a]anull[a]');
m.push('-map','0:v','-map','[a]','-c:v','copy','-c:a','aac','-b:a','192k','-t',String(dur),out);
execFileSync('ffmpeg',m);console.log('ok',out,N,'frames',ev.length,'sfx');
