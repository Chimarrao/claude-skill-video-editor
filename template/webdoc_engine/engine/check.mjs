// gate: (1) DROP; (2) sobreposição entre peças de animação (bolha/rótulo/selo/texto/card) em qualquer instante; (3) peças fora do centro (desequilíbrio)
import {createRequire} from 'module';const rq=createRequire(process.env.NODE_PATH+'/x.js');const puppeteer=rq('puppeteer-core');import path from 'path';import fs from 'fs';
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
// nomes com logo na base (sync_images.py): escritos na tela sem a logo por perto, reprovam
// fontes do config.json: a do sistema que não está instalada, ou o arquivo que não abre, dá erro ao carregar
const semFonte=await p.evaluate(async()=>{const r=[];for(const f of document.fonts){await f.load().catch(()=>0);if(f.status!=='loaded')r.push(window.ESTILO.fontes[f.family.replace(/"/g,'')]||f.family)}return [...new Set(r)]});
console.log('FONTE QUE NÃO ABRIU (instalar no computador ou apontar o arquivo no config.json):',semFonte.length?semFonte.join(' | '):'nenhuma');if(semFonte.length)process.exitCode=1;
const baseLogos=fs.existsSync(HERE+'/logos_base.json')?JSON.parse(fs.readFileSync(HERE+'/logos_base.json','utf8')):{};await p.evaluate(n=>{window.LOGO_BASE=n},Object.keys(baseLogos));const semLogo=new Map(),tapado=new Map();
const END=await p.evaluate('window.DUR');const semPeca=[],blocosAnim=(await p.evaluate('window.D.BLK||[]')).filter(b=>b.k==='A');const bad=new Map();const bal=[];const esticada=new Map();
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
  // texto que é só o nome (com ou sem versão no fim); vale a logo do mesmo conjunto ou outra dela já visível na tela
  const nome=s=>s.normalize('NFD').toLowerCase().replace(/[^a-z0-9. ]/g,'').replace(/ v?[0-9.]+$/,'').replace(/[^a-z0-9]/g,''),base=window.LOGO_BASE_SET||(window.LOGO_BASE_SET=new Set(window.LOGO_BASE));
  const vis=[...document.images].filter(i=>!i.closest('#bg,#av')&&op(i)>.3).map(i=>nome(decodeURIComponent(i.getAttribute('src'))));
  const sem=v.flatMap(x=>[x.e,...x.e.querySelectorAll('*')].filter(e=>!e.children.length&&op(e)>.55).map(e=>[e,nome(e.textContent||'')])).filter(([e,n])=>{if(!base.has(n))return false;
   let topo=e;while(topo.parentElement&&topo.parentElement.id!=='hud'&&topo.parentElement!==document.body)topo=topo.parentElement;return !topo.querySelector('img,svg')&&!vis.some(s=>s.includes(n))}).map(([e,n])=>[e.textContent.trim(),n]);
  let l=1e9,rr=-1e9;v.forEach(x=>{if(x.r.width<1100){l=Math.min(l,x.r.left);rr=Math.max(rr,x.r.right)}});
  const cx=window.ESTILO.avatar.caixa,av=cx?v.filter(x=>Math.min(x.r.right,cx[2])-Math.max(x.r.left,cx[0])>6&&Math.min(x.r.bottom,cx[3])-Math.max(x.r.top,cx[1])>6).map(x=>x.k+':'+x.t):[];
  // nem toda peça passa por ITEMS (tecla, barra, letra solta): vale qualquer imagem ou texto que apareça
  const vazio=!v.length&&![...document.body.querySelectorAll('*')].some(e=>!e.closest('#bg,#av,script,style')&&(e.tagName==='IMG'||(!e.children.length&&e.textContent.trim()))&&e.getBoundingClientRect().width>0&&getComputedStyle(e).visibility!=='hidden'&&op(e)>.3);
  return {out,l,rr,n:v.length,est,sem,av,vazio}});if(r.vazio)semPeca.push(+t.toFixed(2));
 r.av.forEach(k=>{if(!tapado.has(k))tapado.set(k,t)});
 r.sem.forEach(([tx,n])=>{if(!semLogo.has(tx))semLogo.set(tx,[t,n])});
 r.est.forEach(([n,e,w])=>{if(e>(esticada.get(n)||[0])[0])esticada.set(n,[e,t,w])});
 r.out.forEach(([a,c,ar])=>{const k=a+' x '+c;if(!bad.has(k))bad.set(k,[t,ar])});
 if(r.n>=2&&Math.abs((r.l+r.rr)/2-640)>110)bal.push([+t.toFixed(2),Math.round((r.l+r.rr)/2)]);}
console.log('PEÇA ATRÁS DO AVATAR (mudar a peça, ou o canto do avatar no config.json):',tapado.size?[...tapado].map(([k,t])=>k+' (t='+t.toFixed(1)+')').join(' | '):'nenhuma');if(tapado.size)process.exitCode=1;
console.log('SOBREPOSIÇÕES:',bad.size);if(bad.size)process.exitCode=1;for(const [k,[t,a]] of bad)console.log('  t=',t.toFixed(1),k,a+'px²');
console.log('NOME SEM LOGO, e ela existe na base (pôr a logo, ou LOGO_OK no blocks.py):',semLogo.size?[...semLogo].map(([tx,[t,n]])=>tx+' (t='+t.toFixed(1)+', '+baseLogos[n]+')').join(' | '):'nenhum');if(semLogo.size)process.exitCode=1;
{const LIM=1.15,ex=await p.evaluate('window.IMAGENS_EXCECAO||[]');const g=[...esticada].filter(([,[e]])=>e>LIM).map(([n,[e,t]])=>n+' '+e.toFixed(2)+'x (t='+t.toFixed(1)+')');
 console.log('IMAGEM ESTICADA além da resolução dela (trocar por maior ou mostrar menor):',g.length?g.join(' | '):'nenhuma');if(g.length)process.exitCode=1;
 const gr=[...esticada].filter(([n,[,,w]])=>w>1280*.45&&ex.some(x=>n.includes(x))).map(([n])=>n);
 console.log('IMAGEM DE EXCEÇÃO grande demais (até 45% da largura, com moldura de arquivo):',gr.length?gr.join(' | '):'nenhuma');if(gr.length)process.exitCode=1}
// só o fundo na tela entre duas animações: com o plano, dentro de um bloco de animação; no ensaio, sem plano, buraco curto demais para um clipe
{const buracos=[];for(const t of semPeca){const u=buracos[buracos.length-1];if(u&&t-u[1]<=.3)u[1]=t;else buracos.push([t,t])}
 const maus=buracos.map(([a,c])=>[a,c+.25]).filter(([a,c])=>blocosAnim.length?blocosAnim.some(b=>Math.min(c,b.e)-Math.max(a,b.s)>=1.5):c-a>=1.5&&c-a<=2.6&&a>.5&&c<END-1);
 console.log('TELA VAZIA no meio da animação (esticar a peça de antes até perto da próxima):',maus.length?maus.map(([a,c])=>a.toFixed(1)+' a '+c.toFixed(1)).join(' | '):'nenhuma');if(maus.length)process.exitCode=1}
let runs=0,cur=0,last=-9;for(const [t] of bal){cur=(t-last<=.3)?cur+.25:0;if(cur>=3&&cur<3.25){runs++;console.log('  desequilíbrio t≈',t.toFixed(1),'centro',bal.find(b=>b[0]==t)[1])}last=t}
console.log('DESEQUILIBRADOS (>=3s seguidos fora do centro):',runs);if(runs)process.exitCode=1;
const _sc=fs.readFileSync(decodeURIComponent(new URL('./scene.js',import.meta.url).pathname),'utf8');const _g=[...new Set(_sc.match(/[→←↔⇄⇒⇔➜➔⟶⟷]/g)||[])];
{const _gl=(_sc.match(/(text-?[sS]hadow|box-?[sS]hadow)\s*:\s*['"`]?[^;'"`]*rgba\((?!0\s*,\s*0\s*,\s*0)[^)]*\)/g)||[]);console.log('BRILHO-COLORIDO translúcido (proibido: no CapCut vira mancha; usar sombra preta ou painel opaco):',_gl.length?_gl.length+' ocorrência(s)':'nenhum');if(_gl.length)process.exitCode=1}
console.log('SETAS-GLIFO em texto (proibido; usar a seta desenhada `arr`):',_g.length?_g.join(' '):'nenhuma');if(_g.length)process.exitCode=1;
await b.close();
