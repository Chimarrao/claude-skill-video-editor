// uso: node shots.mjs shots.json   (cada item: {id,url,wait,marks:[frases],scroll:"frase" opcional,w,h})
// -> <id>.png (1920x1080) + <id>.json {marks:[{text,rects:[[x,y,w,h]...]}]} em px do PNG. Marcas = frases visíveis na página; ausente = ERRO (gate).
import {createRequire} from 'module';const rq=createRequire(process.env.NODE_PATH+'/x.js');const puppeteer=rq('puppeteer-core');import fs from 'fs';
const spec=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));const only=process.argv[3];
const b=await puppeteer.launch({executablePath:process.env.CHROME,headless:true,args:['--no-sandbox','--disable-gpu','--font-render-hinting=none','--lang=pt-BR']});
for(const s of spec){if(only&&s.id!==only)continue;
 const p=await b.newPage();await p.setViewport({width:1440,height:810,deviceScaleFactor:4/3});
 await p.setUserAgent('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36');
 try{await p.goto(s.url,{waitUntil:'networkidle2',timeout:50000})}catch(e){console.log(s.id,'goto',e.message)}
 await new Promise(r=>setTimeout(r,(s.wait||6)*1000));
 if(s.hide)await p.evaluate(sel=>sel.forEach(q=>document.querySelectorAll(q).forEach(e=>e.style.display='none')),s.hide);
 // aviso de cookies: some sozinho (caixa fixa pequena que fala em cookies)
 await p.evaluate(()=>{for(const e of document.querySelectorAll('body *')){const c=getComputedStyle(e);if((c.position==='fixed'||c.position==='sticky')&&/cookie/i.test(e.textContent)&&e.textContent.length<1500)e.style.display='none'}});
 const norm=t=>t.replace(/\s+/g,' ').trim().toLowerCase();
 const find=async(phrase,scroll)=>p.evaluate((ph,scroll)=>{
  const n=t=>t.replace(/\s+/g,' ').toLowerCase();const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);const nodes=[];let full='';
  while(w.nextNode()){const t=w.currentNode;if(!t.parentElement||/SCRIPT|STYLE|NOSCRIPT/.test(t.parentElement.tagName))continue;nodes.push([t,full.length]);full+=n(t.nodeValue)}
  const i=full.indexOf(n(ph));if(i<0)return null;const j=i+n(ph).length;
  const loc=o=>{for(let k=nodes.length-1;k>=0;k--)if(nodes[k][1]<=o)return [nodes[k][0],Math.min(o-nodes[k][1],nodes[k][0].nodeValue.length)]};
  const [a,ao]=loc(i),[z,zo]=loc(j-1);const r=document.createRange();r.setStart(a,ao);r.setEnd(z,Math.min(zo+1,z.nodeValue.length));
  if(scroll){r.startContainer.parentElement.scrollIntoView({block:'center',behavior:'instant'})}
  return true},phrase,scroll);
 if(s.scroll){const ok=await find(s.scroll,true);if(!ok)console.log('!! scroll nao achou',s.id,s.scroll);await new Promise(r=>setTimeout(r,800))}
 const out=[];
 for(const m of s.marks||[]){
  const rects=await p.evaluate(ph=>{
   const n=t=>t.replace(/\s+/g,' ').toLowerCase();const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);const nodes=[];let full='';
   while(w.nextNode()){const t=w.currentNode;if(!t.parentElement||/SCRIPT|STYLE|NOSCRIPT/.test(t.parentElement.tagName))continue;nodes.push([t,full.length]);full+=n(t.nodeValue)}
   const i=full.indexOf(n(ph));if(i<0)return null;const j=i+n(ph).length;
   const loc=o=>{for(let k=nodes.length-1;k>=0;k--)if(nodes[k][1]<=o)return [nodes[k][0],Math.min(o-nodes[k][1],nodes[k][0].nodeValue.length)]};
   const [a,ao]=loc(i),[z,zo]=loc(j-1);const r=document.createRange();r.setStart(a,ao);r.setEnd(z,Math.min(zo+1,z.nodeValue.length));
   return [...r.getClientRects()].filter(q=>q.width>2&&q.height>2).map(q=>[q.left,q.top,q.width,q.height])},m);
  if(!rects){console.log('!! marca nao achada',s.id,JSON.stringify(m));continue}
  const k=4/3;const lines=[];rects.forEach(([x,y,w,h])=>{const L=lines.find(l=>Math.abs(l[1]-y)<h*.5&&Math.abs(l[3]-h)<h*.6);if(L){const x2=Math.max(L[0]+L[2],x+w);L[0]=Math.min(L[0],x);L[2]=x2-L[0]}else lines.push([x,y,w,h])});
  out.push({text:m,rects:lines.map(l=>l.map(v=>Math.round(v*k)))});
 }
 await p.screenshot({path:`${s.id}.png`});fs.writeFileSync(`${s.id}.json`,JSON.stringify({url:s.url,marks:out}));
 console.log('ok',s.id,out.length+'/'+(s.marks||[]).length,'marcas');await p.close()}
await b.close();
