// gate: (1) DROP; (2) sobreposição entre peças de animação (bolha/rótulo/selo/texto/card) em qualquer instante; (3) peças fora do centro (desequilíbrio)
import {createRequire} from 'module';const rq=createRequire(process.env.NODE_PATH+'/x.js');const puppeteer=rq('puppeteer-core');import path from 'path';
const HERE=path.dirname(decodeURIComponent(new URL(import.meta.url).pathname));
const b=await puppeteer.launch({executablePath:process.env.CHROME,headless:true,args:['--no-sandbox','--allow-file-access-from-files','--disable-gpu']});
const p=await b.newPage();await p.setViewport({width:1280,height:720});p.on('pageerror',e=>console.log('ERR',e.message));
await p.goto('file://'+HERE+'/stage.html?ov=1');await p.waitForFunction('window.READY',{timeout:30000});
console.log('DROP:',(await p.evaluate('window.DROP')).join(' | '));
{const ti=await p.evaluate('window.TXTICON||[]'),fx=await p.evaluate('window.FSX||[]'),si=await p.evaluate('window.SMALLICON||[]');
 console.log('ÍCONE-TEXTO em bolha (proibido; usar logo/ícone real):',ti.length?ti.join(' | '):'nenhum');
 console.log('RÓTULO com fonte fora do padrão:',fx.length?fx.join(' | '):'nenhum');
 console.log('ÍCONE PEQUENO (<50% da bolha):',si.length?si.join(' | '):'nenhum');if(ti.length||fx.length||si.length)process.exitCode=1;
 const lc=await p.evaluate('window.LOGOCUT||[]'),lo=await p.evaluate('window.LOGOLOW||[]'),tb=(await p.evaluate('window.TERMS||[]')).filter(x=>x[1]<480),dr=await p.evaluate('window.DROP');
 console.log('LOGO CORTADA na bolha (proibido):',lc.length?lc.join(' | '):'nenhuma');
 console.log('LOGO EM BAIXA (menos pixels que o tamanho em tela):',lo.length?lo.join(' | '):'nenhuma');
 console.log('TERMINAL pequeno (<480px; tem que abrir no tamanho máximo):',tb.length?tb.map(x=>x.join(' ')).join(' | '):'nenhum');
 const fi=await p.evaluate(async()=>{await Promise.all([...document.images].map(i=>i.decode().catch(()=>0)));return [...document.images].filter(i=>!i.naturalWidth).map(i=>i.getAttribute('src'))});
 console.log('IMAGEM QUE NÃO ABRIU (arquivo faltando):',fi.length?fi.join(' | '):'nenhuma');
 if(lc.length||lo.length||tb.length||dr.length||fi.length)process.exitCode=1}
const END=await p.evaluate('window.DUR');const bad=new Map();const bal=[];const esticada=new Map();
for(let t=0.2;t<END;t+=0.25){await p.evaluate(t=>window.__seek(t),t);
 const r=await p.evaluate(()=>{const op=e=>{let o=1;for(let x=e;x&&x!==document.body;x=x.parentElement)o*=parseFloat(getComputedStyle(x).opacity);return o};
  const v=window.ITEMS.map(([e,k])=>({e,k,o:op(e),r:e.getBoundingClientRect(),t:(e.textContent||'').trim().slice(0,28)})).filter(x=>x.o>.55&&x.r.width>0);
  const out=[];for(let i=0;i<v.length;i++)for(let j=i+1;j<v.length;j++){const a=v[i],c=v[j];
   if(a.e.closest('[style*="z-index: 5"]')&&a.e.parentElement===c.e.parentElement)continue;
   const w=Math.min(a.r.right,c.r.right)-Math.max(a.r.left,c.r.left),h=Math.min(a.r.bottom,c.r.bottom)-Math.max(a.r.top,c.r.top);
   if(w>6&&h>6&&w*h>300)out.push([a.k+':'+a.t,c.k+':'+c.t,Math.round(w*h)])}
  // imagem exibida maior que a própria resolução (saída 1920 = 1,5x a página); svg não perde qualidade
  const est=[...document.images].filter(i=>i.naturalWidth&&!/\.svg/.test(i.src)&&!i.closest('#bg,#av')&&op(i)>.3).map(i=>{const q=i.getBoundingClientRect(),a=q.width/i.naturalWidth,c=q.height/i.naturalHeight;
   const escala=(getComputedStyle(i).objectFit==='cover'?Math.max(a,c):Math.min(a,c))*1.5;return [decodeURIComponent(i.src.split('/assets/').pop()),escala,q.width]}).filter(x=>x[2]>0);
  let l=1e9,rr=-1e9;v.forEach(x=>{if(x.r.width<1100){l=Math.min(l,x.r.left);rr=Math.max(rr,x.r.right)}});
  return {out,l,rr,n:v.length,est}});
 r.est.forEach(([n,e,w])=>{if(e>(esticada.get(n)||[0])[0])esticada.set(n,[e,t,w])});
 r.out.forEach(([a,c,ar])=>{const k=a+' x '+c;if(!bad.has(k))bad.set(k,[t,ar])});
 if(r.n>=2&&Math.abs((r.l+r.rr)/2-640)>110)bal.push([+t.toFixed(2),Math.round((r.l+r.rr)/2)]);}
console.log('SOBREPOSIÇÕES:',bad.size);if(bad.size)process.exitCode=1;for(const [k,[t,a]] of bad)console.log('  t=',t.toFixed(1),k,a+'px²');
{const LIM=1.15,ex=await p.evaluate('window.IMAGENS_EXCECAO||[]');const g=[...esticada].filter(([,[e]])=>e>LIM).map(([n,[e,t]])=>n+' '+e.toFixed(2)+'x (t='+t.toFixed(1)+')');
 console.log('IMAGEM ESTICADA além da resolução dela (trocar por maior ou mostrar menor):',g.length?g.join(' | '):'nenhuma');if(g.length)process.exitCode=1;
 const gr=[...esticada].filter(([n,[,,w]])=>w>1280*.45&&ex.some(x=>n.includes(x))).map(([n])=>n);
 console.log('IMAGEM DE EXCEÇÃO grande demais (até 45% da largura, com moldura de arquivo):',gr.length?gr.join(' | '):'nenhuma');if(gr.length)process.exitCode=1}
let runs=0,cur=0,last=-9;for(const [t] of bal){cur=(t-last<=.3)?cur+.25:0;if(cur>=3&&cur<3.25){runs++;console.log('  desequilíbrio t≈',t.toFixed(1),'centro',bal.find(b=>b[0]==t)[1])}last=t}
console.log('DESEQUILIBRADOS (>=3s seguidos fora do centro):',runs);if(runs)process.exitCode=1;
import fs from 'fs';const _sc=fs.readFileSync(decodeURIComponent(new URL('./scene.js',import.meta.url).pathname),'utf8');const _g=[...new Set(_sc.match(/[→←↔⇄⇒⇔➜➔⟶⟷]/g)||[])];
{const _gl=(_sc.match(/(text-?[sS]hadow|box-?[sS]hadow)\s*:\s*['"`]?[^;'"`]*rgba\((?!0\s*,\s*0\s*,\s*0)[^)]*\)/g)||[]);console.log('BRILHO-COLORIDO translúcido (proibido: no CapCut vira mancha; usar sombra preta ou painel opaco):',_gl.length?_gl.length+' ocorrência(s)':'nenhum');if(_gl.length)process.exitCode=1}
console.log('SETAS-GLIFO em texto (proibido; usar a seta desenhada `arr`):',_g.length?_g.join(' '):'nenhuma');if(_g.length)process.exitCode=1;
await b.close();
