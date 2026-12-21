// Rasteriza SVGs em PNG com fundo transparente usando o Chrome headless da skill (não precisa de cairosvg/inkscape).
// Uso: CHROME=... NODE_PATH=... node svg2png.mjs <tamanho> <entrada.svg> <saida.png> [<entrada2.svg> <saida2.png> ...]
import {createRequire} from 'module';const rq=createRequire(process.env.NODE_PATH+'/x.js');const puppeteer=rq('puppeteer-core');import fs from 'fs';
const [size,...a]=process.argv.slice(2);const S=+size;
const b=await puppeteer.launch({executablePath:process.env.CHROME,headless:true,args:['--no-sandbox','--allow-file-access-from-files','--disable-gpu']});
const p=await b.newPage();await p.setViewport({width:S,height:S});
for(let i=0;i<a.length;i+=2){
  const svg=fs.readFileSync(a[i],'utf8').replace(/<\?xml[^>]*\?>/,'');
  await p.setContent(`<html><body style="margin:0;background:transparent"><div style="width:${S}px;height:${S}px;display:flex;align-items:center;justify-content:center" id=c>${svg}</div></body></html>`);
  await p.evaluate(S=>{const s=document.querySelector('svg');if(!s.getAttribute('viewBox')){const w=s.getAttribute('width')||S,h=s.getAttribute('height')||S;s.setAttribute('viewBox',`0 0 ${parseFloat(w)} ${parseFloat(h)}`)}s.removeAttribute('width');s.removeAttribute('height');s.style.maxWidth=S+'px';s.style.maxHeight=S+'px';s.style.width=S+'px';s.style.height=S+'px'},S);
  await p.screenshot({path:a[i+1],omitBackground:true,clip:{x:0,y:0,width:S,height:S}});console.log('ok',a[i+1]);
}
await b.close();
