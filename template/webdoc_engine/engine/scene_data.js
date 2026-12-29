/* ================= KIT DADOS E SIGLAS — entra na cena entre o scene_head.js e o scene_body.js =================
   Siglas: acronym(t0,t1,estilo,partes,[frase,instante]). Dados: 13 cenas prontas, todas (t0,t1,opções).
   Cada cena tem passos com nome (tabela no README); `at:{passo:t('a_x')}` prende o passo à fala, e os outros seguem no ritmo padrão.
   Passo sem tempo para o anterior terminar, passo com nome errado ou cena mais curta que o necessário viram DROP (o check.mjs falha).
   Ícones são sempre citados pela cena do vídeo (`icons:[...]`), porque o sync_images.py só copia o que está escrito nela. */
const RED_='#ff5a5a',BLU_='#4aa3ff',WHT_='#ffffff',DIM_='#9aa7af',INK_='#101010',SCRAMBLE='x9$kQ!7v';
/* relógio da cena: converte o tempo do desenho original para o do vídeo; `need` é o fim do último movimento */
function sceneClock(name,t0,t1,steps,need,at){at=at||{};const f=fitA(t0,t1,name);if(!f)return null;[t0,t1]=f;const marks=[[0,t0]];
 Object.keys(at).forEach(k=>{if(!(k in steps))DROP.push(`DROP ${name}: passo desconhecido "${k}"`)});
 Object.entries(steps).forEach(([k,n])=>{if(at[k]==null)return;const [pn,pr]=marks[marks.length-1],missing=(n-pn)-(at[k]-pr);
  if(missing>.6)DROP.push(`DROP ${name}: passo "${k}" cedo demais, faltam ${missing.toFixed(1)}s`);marks.push([n,at[k]])});
 const w=n=>{let q=marks[0];marks.forEach(m=>{if(n>=m[0]-1e-6)q=m});return q[1]+n-q[0]};
 if(w(need)>t1+.05)DROP.push(`DROP ${name}: precisa de mais ${(w(need)-t1).toFixed(1)}s`);
 return {name,t0,t1,w}}
/* ícones que a cena do vídeo tem que citar */
function sceneIcons(c,list,n){if(!list||list.length<n){DROP.push(`DROP ${c.name}: faltam ícones (pede ${n})`);return null}return list}
const show=(d,from,to,dur,at,ease)=>{gsap.set(d,from);tl.to(d,Object.assign({duration:dur,ease:ease||'power2.out',immediateRender:false},to),at)};
const hide=(d,at)=>tl.to(d,{opacity:0,duration:.3,immediateRender:false},at);
/* nó: a mesma bolha do resto do vídeo; ring pisca o anel quando o dado chega */
const dot=(c,x,y,icon,label,at,o)=>bub(x,y,ph(icon),label,c.w(at),c.t1,(o||{}).c||'#fff',{s:(o||{}).s||150});
function ring(c,d,at,col){const k=d.firstChild;if(!k)return;at=c.w(at);col=col||OKC;gsap.set(k,{outline:'0px solid '+col,outlineOffset:'0px'});
 tl.to(k,{outline:'12px solid '+col,duration:.15,immediateRender:false},at);tl.to(k,{outline:'0px solid '+col,duration:.35,immediateRender:false},at+.18)}
/* caminho desenhado (atrás das bolhas); devolve o traço, para as pílulas andarem nele */
function route(c,d,col,at,o){o=o||{};const w=mk('',`<svg width="1280" height="720" viewBox="0 0 1280 720" fill="none"><path d="${d}" stroke="${col}" stroke-width="${o.w||5}" stroke-linecap="round" stroke-linejoin="round"/></svg>`,null,{position:'absolute',left:0,top:0,zIndex:3});
 const p=w.querySelector('path'),len=p.getTotalLength()+1;gsap.set(p,{strokeDasharray:len,strokeDashoffset:len});gsap.set(w,{opacity:0});tl.set(w,{opacity:1},c.w(at));tl.to(p,{strokeDashoffset:0,duration:o.d||.6,ease:'power1.inOut',immediateRender:false},c.w(at));hide(w,c.t1);return p}
/* pílula que anda no caminho e sai de trás das bolhas; texto e cor podem depender do progresso (0 a 1) */
function travel(c,p,text,col,at,dur,o){o=o||{};const f=typeof text==='function'?text:()=>text,g=typeof col==='function'?col:()=>col,len=p.getTotalLength(),q={p:0},a=o.from||0,b=o.to==null?1:o.to;
 const d=mk('',f(0),null,{position:'absolute',left:0,top:0,padding:'8px 20px',borderRadius:30,background:'#0a101e',border:'3px solid #fff',font:'700 27px/1.2 JBM,monospace',whiteSpace:'nowrap',zIndex:4});
 const put=()=>{const k=o.rev?1-q.p:q.p,z=p.getPointAtLength(len*(a+k*(b-a))),s=f(q.p);if(d.textContent!==s)d.textContent=s;d.style.color=d.style.borderColor=g(q.p);d.style.transform=`translate(${z.x}px,${z.y}px) translate(-50%,-50%)`};put();
 at=c.w(at);gsap.set(d,{opacity:0});tl.to(d,{opacity:1,duration:.18,immediateRender:false},at);tl.to(q,{p:1,duration:dur,ease:o.ease||'power1.inOut',immediateRender:false,onUpdate:put},at);tl.to(d,{opacity:0,duration:.2,immediateRender:false},at+dur+.05);ev(at,'tick')}
/* texto solto centrado em x; e a placa com a conclusão */
function label(c,x,y,w,text,col,at,o){o=o||{};const d=mk('',`<span style="display:inline-block">${text}</span>`,null,{position:'absolute',left:x-w/2,top:y,width:w,textAlign:'center',font:`800 ${o.fs||30}px/1.2 Inter,sans-serif`,color:col,zIndex:6});reg(d.firstChild,'txt');show(d,{opacity:0},{opacity:1},.3,c.w(at));hide(d,o.out==null?c.t1:c.w(o.out));return d}
function plate(c,text,at,y,col){const d=mk('',`<span style="display:inline-block;background:${col||AMB};color:${INK_};font:400 42px/1.2 Anton,sans-serif;padding:9px 26px;border-radius:8px">${text}</span>`,null,{position:'absolute',left:0,top:y,width:1280,textAlign:'center',zIndex:7});
 reg(d.firstChild,'selo');show(d,{opacity:0,y:16},{opacity:1,y:0},.35,c.w(at));ev(c.w(at),'hit');hide(d,c.t1);return d}
const box=(c,css,text,at,o)=>{o=o||{};const d=mk('',text||'',null,Object.assign({position:'absolute',boxSizing:'border-box',zIndex:2},css));if(o.reg)reg(d,'bloco');show(d,o.from||{opacity:0},Object.assign({opacity:1},o.to),o.d||.3,c.w(at));hide(d,c.t1);return d};
const maybePlate=(c,o,at,y,col)=>{if(o.end)plate(c,o.end,at,y,col)};

/* ---------- siglas: partes = [[letras,'Word',acesas,'português',instante],...]; acesas = quantas do começo, ou a lista de posições ----------
   'open'   a palavra se abre e cada grupo ganha o significado embaixo (até 4 grupos)
   'rows'   uma linha por grupo (até 3)
   'prompt' o comando digitado no terminal, com uma chave por grupo e um significado por vez */
const ACR_COLORS=[AMB,OKC,BLU_,'#ff8f70'];
const lit=(word,n,col)=>{const on=Array.isArray(n)?n:[...Array(n).keys()];return [...word].map((x,i)=>on.includes(i)?`<b style="color:${col};font-weight:inherit">${x}</b>`:x).join('')};
function acronym(t0,t1,style,parts,end){const word=parts.map(p=>p[0]).join(''),name='sigla '+word,f=fitA(t0,t1,name);if(!f)return;[t0,t1]=f;const c={name,t0,t1,w:n=>n},n=parts.length,last=parts[n-1][4];
 if(!['open','rows','prompt'].includes(style)||n>(style==='rows'?3:4)){DROP.push(`DROP ${name}: estilo ou quantidade de grupos`);return}
 parts.forEach((p,i)=>{const before=i?parts[i-1][4]+.5:t0+(style==='open'?1.3:.6);if(p[4]<before)DROP.push(`DROP ${name}: "${p[0]}" cedo demais`)});
 if(Math.max(last,end?end[1]:0)>t1-1)DROP.push(`DROP ${name}: sem tempo de ler o fim`);
 const mono=(size,line)=>`700 ${size}px/${line}px JBM,monospace`,meaning=(p,col,a,b,gap)=>`<div style="font:800 ${a}px/1.15 Inter,sans-serif;color:#fff">${lit(p[1],p[2],col)}</div><div style="font:500 ${b}px/1.3 Inter,sans-serif;color:#d3dce0;margin-top:${gap}px">${p[3]}</div>`;
 const add=(css,html,kind)=>{const d=mk('',html,null,Object.assign({position:'absolute',boxSizing:'border-box',zIndex:5},css));if(kind)reg(d,kind);hide(d,t1);return d};
 if(style==='open'){const size=190,ch=size*.6,cw=Math.min(400,1140/n);let off=0;const total=word.length*ch;
  parts.forEach((p,i)=>{const col=ACR_COLORS[i],at=p[4],w=p[0].length*ch,x=640+(i-(n-1)/2)*cw,x0=640-total/2+off+w/2;off+=w;
   if(w>cw)DROP.push(`DROP ${name}: "${p[0]}" não cabe na coluna`);
   const g=add({left:x-w/2,top:100,width:w,textAlign:'center',font:mono(size,230),color:'#fff'},p[0]);gsap.set(g,{opacity:0,x:x0-x});tl.to(g,{opacity:1,duration:.4,immediateRender:false},t0);tl.to(g,{x:0,duration:.6,ease:'power3.inOut',immediateRender:false},t0+.7);tl.to(g,{color:col,duration:.25,immediateRender:false},at);
   const b=add({left:x-cw/2+18,top:340,width:cw-36,height:8,borderRadius:4,background:col});show(b,{scaleX:0},{scaleX:1},.35,at);
   const m=add({left:x-cw/2+6,top:366,width:cw-12,textAlign:'center'},meaning(p,col,p[1].length>12?36:46,32,8),'txt');show(m,{opacity:0,y:-14},{opacity:1,y:0},.35,at+.12);ev(at,'tick')})}
 if(style==='rows'){const rh=n>2?138:165,y0=n>2?56:80,ch=96*.6,big=Math.max(...parts.map(p=>p[0].length))*ch+44,rows=[];
  parts.forEach((p,i)=>{const col=ACR_COLORS[i],y=y0+i*rh,at=p[4];
   const g=add({left:0,top:y,width:big,height:rh-22,font:mono(96,rh-22),textAlign:'center',color:INK_,background:col,borderRadius:10},p[0],'bloco');show(g,{opacity:0,y:-30},{opacity:1,y:0},.35,t0+i*.15);
   const m=add({left:big+36,top:y,height:rh-22,display:'flex',flexDirection:'column',justifyContent:'center',whiteSpace:'nowrap'},meaning(p,col,54,34,0),'txt');show(m,{clipPath:'inset(0 100% 0 0)',opacity:0},{clipPath:'inset(0 0% 0 0)',opacity:1},.5,at);ev(at,'tick');rows.push(g,m)});
  const right=Math.max(...rows.map(d=>d.offsetLeft+d.offsetWidth)),dx=640-right/2;rows.forEach(d=>{d.style.left=d.offsetLeft+dx+'px'});if(right>1180)DROP.push(`DROP ${name}: texto largo demais`)}
 if(style==='prompt'){const size=170,ch=size*.6,x0=640-word.length*ch/2+.75*ch;let off=0;if(word.length>8)DROP.push(`DROP ${name}: palavra longa demais para o terminal`);
  const bg=add({left:110,top:60,width:1060,height:250,background:'#12181c',border:'2px solid #3a474e',borderRadius:12,zIndex:4});show(bg,{opacity:0},{opacity:1},.2,t0);const d0=add({left:x0-1.5*ch,top:75,font:mono(size,210),color:OKC},'$');show(d0,{opacity:0},{opacity:1},.2,t0);
  const glyphs=[...word].map((x,i)=>{const g=add({left:x0+i*ch,top:75,width:ch,font:mono(size,210),color:'#fff'},x);gsap.set(g,{opacity:0});tl.set(g,{opacity:1},t0+.15+i*Math.min(.12,.4/word.length));return g});
  parts.forEach((p,i)=>{const col=ACR_COLORS[i],at=p[4],w=p[0].length*ch,x=x0+off*ch;for(let k=0;k<p[0].length;k++)tl.to(glyphs[off+k],{color:col,duration:.2,immediateRender:false},at);off+=p[0].length;
   const b=add({left:x+8,top:280,width:w-16,height:16,border:'6px solid '+col,borderTop:'none',borderRadius:'0 0 8px 8px'});show(b,{opacity:0},{opacity:1},.2,at);
   const m=add({left:110,top:340,width:1060,textAlign:'center'},meaning(p,col,74,44,8),'txt');show(m,{opacity:0,y:-12},{opacity:1,y:0},.3,at+.05);if(i<n-1)hide(m,parts[i+1][4]-.3);ev(at,'tick')})}
 if(end)plate(c,end[0],end[1],560)}

/* ---------- 1. ida e volta: icons [quem pede, quem responde], labels, talks [[pergunta, resposta],...] ---------- */
function roundTrip(t0,t1,o){const n=o.talks.length,steps={};o.talks.forEach((x,i)=>{steps['ask'+(i+1)]=1.6+i*3.1;steps['answer'+(i+1)]=3.1+i*3.1});steps.end=1.6+n*3.1;
 const c=sceneClock('ida e volta',t0,t1,steps,o.end?steps.end+.6:steps.end-.3,o.at),ic=c&&sceneIcons(c,o.icons,2);if(!ic)return;
 const a=dot(c,200,310,ic[0],o.labels[0],.1),b=dot(c,1080,310,ic[1],o.labels[1],.3),up=route(c,'M290 260C480 120 800 120 990 260',AMB,.6),down=route(c,'M990 360C800 500 480 500 290 360',OKC,.9);
 o.talks.forEach(([q,r],i)=>{const s=1.6+i*3.1;travel(c,up,q,AMB,s,1.2,{from:.1,to:.9});ring(c,b,s+1.2,AMB);travel(c,down,r,OKC,s+1.5,1.2,{from:.17,to:.83});ring(c,a,s+2.7)});maybePlate(c,o,steps.end,555)}
/* ---------- 2. aberto ou cifrado: icons [aparelho, servidor, espião], lanes [aberto, cifrado], secret ---------- */
function wiretap(t0,t1,o){const c=sceneClock('aberto ou cifrado',t0,t1,{open:1.6,sealed:4.6},7,o.at),ic=c&&sceneIcons(c,o.icons,3);if(!ic)return;const secret=o.secret||'senha123';
 [[165,RED_],[440,OKC]].forEach(([y,col],i)=>{label(c,130,y-24,220,o.lanes[i],col,.1+i*.2,{fs:40});dot(c,330,y,ic[0],'',.2,{s:120});dot(c,1040,y,ic[1],'',.3,{s:120});const p=route(c,`M400 ${y}H970`,col,.5);dot(c,685,y+105,ic[2],'',.6,{s:100});const s=1.6+i*3;
  travel(c,p,i?q=>q<.08||q>.93?secret:SCRAMBLE:secret,col,s,2.2,{ease:'none'});label(c,890,y+80,290,i?SCRAMBLE:secret,col,s+1.15,{fs:36});label(c,890,y+126,290,(o.reads||['leu tudo','não entende nada'])[i],'#fff',s+1.15,{fs:26})})}
/* ---------- 3. túnel: icons [aparelho, servidor, destino, espião], labels (4), sends [ida, volta], seen ---------- */
function tunnel(t0,t1,o){const c=sceneClock('túnel',t0,t1,{enter:2.4,leave:4.5,back:5.5},8.3,o.at),ic=c&&sceneIcons(c,o.icons,4);if(!ic)return;const [out,home]=o.sends,L=o.labels;
 dot(c,150,280,ic[0],L[0],.1);dot(c,830,280,ic[1],L[1],.3);const g=dot(c,1130,280,ic[2],L[2],.5);
 box(c,{left:262,top:215,width:460,height:130,border:'5px solid '+OKC,borderRadius:65,background:'#0c2417'},'',.8,{from:{opacity:0,clipPath:'inset(0 100% 0 0)'},to:{clipPath:'inset(0 0% 0 0)'},d:.7});
 const p=route(c,'M225 280H760',OKC,1.2,{w:3}),q=route(c,'M905 280H1055',WHT_,1.4,{w:3});dot(c,492,480,ic[3],L[3],1.5,{s:120});route(c,'M492 412V356',RED_,2);
 const inside=(a,b)=>x=>x>a&&x<b;const i1=inside(.16,.86),i2=inside(.14,.84);travel(c,p,x=>i1(x)?SCRAMBLE:out,x=>i1(x)?OKC:WHT_,2.4,1.9,{ease:'none'});travel(c,q,out,WHT_,4.5,.6);ring(c,g,5.1);
 travel(c,q,home,AMB,5.5,.6,{rev:1});travel(c,p,x=>i2(x)?SCRAMBLE:home,x=>i2(x)?OKC:AMB,6.3,1.9,{rev:1,ease:'none'});label(c,860,462,340,o.seen||'Só vê rabiscos',RED_,3.4,{fs:36})}
/* ---------- 4. mistura de tintas (troca de chaves): icons [espião], sides [você, servidor], captions (4) ---------- */
function paintMix(t0,t1,o){const c=sceneClock('mistura de tintas',t0,t1,{base:.5,secret:2.8,trade:5.1,same:7.4},10,o.at),ic=c&&sceneIcons(c,o.icons,1);if(!ic)return;
 const say=o.captions||['1. Combinam uma cor em público','2. Cada um soma a sua cor secreta','3. Trocam só as misturas','4. Somam o segredo de novo: mesma cor'];
 label(c,250,30,300,o.sides[0],'#fff',.1,{fs:40});label(c,1030,30,300,o.sides[1],'#fff',.1,{fs:40});label(c,640,38,340,o.public||'Todo mundo vê',DIM_,.1,{fs:28});box(c,{left:460,top:84,width:360,height:430,border:'3px dashed '+DIM_,borderRadius:14},'',.1);dot(c,640,415,ic[0],'',.4,{s:120,c:RED_});
 const can=(x,y,col,at,size)=>box(c,{left:x-(size||120)/2,top:y-(size||120)/2,width:size||120,height:size||120,borderRadius:'50%',background:col,border:'5px solid #fff',zIndex:6},'',at,{from:{opacity:0,scale:.7},to:{scale:1}});
 const move=(d,to,dur,at)=>tl.to(d,Object.assign({duration:dur,ease:'power2.inOut',immediateRender:false},to),c.w(at)),gone=(list,at)=>tl.to(list,{opacity:0,duration:.2,immediateRender:false},c.w(at));
 const Y='#ffd23c',B='#2f7bff',V='#e2354b';[[.5,2.6],[2.8,4.9],[5.1,7.2],[7.4,null]].forEach(([a,b],i)=>label(c,640,612,900,say[i],AMB,a,{fs:34,out:b}));
 can(640,170,Y,.6);const yl=can(640,170,Y,1.2),yr=can(640,170,Y,1.2);move(yl,{x:-460},.7,1.5);move(yr,{x:460},.7,1.5);
 const sl=can(320,170,B,2.9),sr=can(960,170,V,2.9);move(yl,{x:-390,y:150},.6,3.6);move(sl,{x:-70,y:150},.6,3.6);move(yr,{x:390,y:150},.6,3.6);move(sr,{x:70,y:150},.6,3.6);
 const ml=can(250,320,'#4fb35a',4.2),mr=can(1030,320,'#f07f2b',4.2);gone([yl,yr,sl,sr],4.3);move(ml,{x:780},1.4,5.4);move(mr,{x:-780},1.4,5.4);[[ml,-40],[mr,40]].forEach(([d,y])=>{move(d,{y},.7,5.4);move(d,{y:0},.7,6.1)});
 const s2=can(120,470,B,7.5,90),s3=can(1160,470,V,7.5,90);move(s2,{x:130,y:-150},.5,8);move(s3,{x:-130,y:-150},.5,8);can(250,320,'#8a5236',8.5,170);can(1030,320,'#8a5236',8.5,170);gone([s2,s3,ml,mr],8.6);label(c,640,262,330,o.spy||'Quem espiou não tem esta cor',RED_,9)}
/* ---------- 5. desafio e assinatura: icons [chave, cadeado], labels [computador, chave, servidor], sends [desafio, resposta] ---------- */
function keyChallenge(t0,t1,o){const c=sceneClock('desafio e assinatura',t0,t1,{ask:1.7,sign:3.8,end:5.6},6.2,o.at),ic=c&&sceneIcons(c,o.icons,2);if(!ic)return;const L=o.labels,S=o.sends||['assine isto: 7f3a','assinatura'];
 box(c,{left:60,top:110,width:400,height:420,border:'4px solid '+OKC,borderRadius:16,background:'#0c1a14'},'',.1);label(c,260,126,380,L[0],'#fff',.2,{fs:32});const k=dot(c,260,300,ic[0],L[1],.4,{c:AMB});label(c,260,470,380,o.stays||'nunca sai daqui',OKC,.8);const v=dot(c,1040,300,ic[1],L[2],.5);
 const a=route(c,'M950 250H480',WHT_,1),b=route(c,'M480 350H950',AMB,1.1);travel(c,a,S[0],WHT_,1.7,1.4);ring(c,k,3.2,AMB);label(c,715,165,420,o.note||'desafio novo a cada vez',DIM_,1.8,{fs:26});travel(c,b,S[1],AMB,3.8,1.4);ring(c,v,5.3);plate(c,o.end||'Confere: pode entrar',5.6,566,OKC)}
/* ---------- 6. camadas reaproveitadas: icons [de onde vem], hub, first {title,layers (de baixo para cima, 3)}, second {title,top}, have ---------- */
function layerReuse(t0,t1,o){const c=sceneClock('camadas',t0,t1,{first:.9,reuse:3.7,last:4.9,end:5.9},o.end?6.5:5.8,o.at),ic=c&&sceneIcons(c,o.icons,1);if(!ic)return;const cols=[BLU_,OKC,AMB],Y=[400,294,188];
 dot(c,170,240,ic[0],o.hub,.1);label(c,560,30,330,o.first.title,'#fff',.3,{fs:32});label(c,940,30,330,o.second.title,'#fff',.3,{fs:32});
 const layer=(x,y,text,col,at)=>box(c,{left:x-160,top:y,width:320,height:92,background:col,color:INK_,font:'800 29px/92px Inter,sans-serif',textAlign:'center',borderRadius:8,zIndex:5,whiteSpace:'nowrap'},text,at,{reg:1,d:.75,from:{opacity:0,x:170-x,y:220-y,scale:.3},to:{x:0,y:0,scale:1}});
 o.first.layers.forEach((x,i)=>layer(560,Y[i],x,cols[i],.9+i*.7));[0,1].forEach(i=>{const at=3.7+i*.5;box(c,{left:780,top:Y[i],width:320,height:92,border:'4px dashed '+cols[i],color:cols[i],font:'800 29px/84px Inter,sans-serif',textAlign:'center',borderRadius:8,zIndex:5},o.have||'Já tenho',at,{reg:1});route(c,`M728 ${Y[i]+46}H772`,cols[i],at-.1,{d:.2})});
 layer(940,Y[2],o.second.top,AMB,4.9);maybePlate(c,o,5.9,552)}
/* ---------- 7. duas pilhas: left/right {title,base,rows:[[texto,'bad'|'ok'|'app'],...] (de baixo para cima),copies}, wait/ready ---------- */
function stackCompare(t0,t1,o){const c=sceneClock('duas pilhas',t0,t1,{stacks:1.4,start:3.2,end:7.1},o.end?7.7:6.9,o.at);if(!c)return;const col={bad:RED_,ok:OKC,app:AMB,dark:'#56656f'};
 const block=(x,y,w,h,text,color,at,dark)=>box(c,{left:x,top:y,width:w,height:h,background:color,color:dark?'#fff':INK_,font:'800 26px/1 Inter,sans-serif',display:'flex',alignItems:'center',justifyContent:'center',borderRadius:7,zIndex:5,whiteSpace:'nowrap'},text,at,{reg:1,from:{opacity:0,y:-24},to:{y:0}});
 [[o.left,100,3.4],[o.right,660,.25]].forEach(([s,x,slow])=>{label(c,x+230,20,460,s.title,'#fff',.1,{fs:38});block(x,504,460,62,o.ground,'#3a4a55',.4,1);block(x,434,460,62,s.base[0],col[s.base[1]],.8,s.base[1]==='dark');
  const n=s.copies,w=(460-(n-1)*10)/n;for(let i=0;i<n;i++)s.rows.forEach(([text,kind],j)=>block(x+i*(w+10),350-j*84,w,76,text,col[kind],1.4+i*(1.0/n)+j*.35));
  const bar=box(c,{left:x,top:92,width:460,height:46,border:'3px solid #7b8b95',borderRadius:23,overflow:'hidden'},`<div style="height:100%;background:${OKC};transform-origin:0 0"></div><div style="position:absolute;inset:0;font:800 24px/40px Inter,sans-serif;text-align:center;color:#fff"></div>`,3.2,{d:.2}),[fill,word]=bar.children,[wait,ready]=o.states||['ligando','pronto'];word.textContent=wait;
  gsap.set(fill,{scaleX:0});tl.to(fill,{scaleX:1,duration:slow,ease:'none',immediateRender:false},c.w(3.5));tl.set(word,{textContent:ready,color:INK_},c.w(3.5)+slow)});maybePlate(c,o,7.1,596)}
/* ---------- 8. árvore de família: root/trunk [ícone, nome], leaves [[ícone, nome],...] (2 ou 3) ---------- */
function familyTree(t0,t1,o){const n=o.leaves.length,steps={trunk:.7};o.leaves.forEach((x,i)=>{steps['leaf'+(i+1)]=1.9+i*.6});steps.end=3+n*.6;const c=sceneClock('árvore de família',t0,t1,steps,o.end?steps.end+.6:steps.end,o.at);if(!c)return;
 if(n<2||n>3)DROP.push('DROP árvore de família: use 2 ou 3 galhos');const ys=n===3?[90,290,490]:[160,420];dot(c,220,290,o.root[0],o.root[1],.1,{s:140});route(c,'M302 290H498',o.colors?o.colors[0]:RED_,.7);dot(c,580,290,o.trunk[0],o.trunk[1],1.2,{s:140});
 o.leaves.forEach(([icon,name],i)=>{route(c,`M662 290C770 290 770 ${ys[i]} 878 ${ys[i]}`,o.colors?o.colors[1]:'#ff8a3c',1.9+i*.6);dot(c,960,ys[i],icon,name,2.4+i*.6,{s:120})});maybePlate(c,o,steps.end,624)}
/* ---------- 9. sincronização: icons [em cima, esquerda, direita, no meio], labels (3), files [da direita, da esquerda] ---------- */
function peerSync(t0,t1,o){const c=sceneClock('sincronização',t0,t1,{first:2,second:4.1,end:5.9},o.end?6.5:5.9,o.at),ic=c&&sceneIcons(c,o.icons,4);if(!ic)return;const L=o.labels,p=dot(c,640,110,ic[0],'',.1,{s:140}),l=dot(c,300,420,ic[1],L[1],.3,{s:140}),r=dot(c,980,420,ic[2],L[2],.5,{s:140});label(c,850,88,260,L[0],'#fff',.3);
 const a=route(c,'M925 360L725 185',BLU_,.9),b=route(c,'M895 420H385',BLU_,1),d=route(c,'M355 360L555 185',BLU_,1.1);dot(c,640,320,ic[3],'',1.2,{s:104});
 travel(c,a,o.files[0],AMB,2,1.3);travel(c,b,o.files[0],AMB,2,1.3);ring(c,p,3.3);ring(c,l,3.3);travel(c,b,o.files[1],OKC,4.1,1.3,{rev:1});travel(c,d,o.files[1],OKC,4.1,1.3);ring(c,p,5.4);ring(c,r,5.4);maybePlate(c,o,5.9,584)}
/* ---------- 10. porteiro: icons [de fora, filtro, dentro], labels (3), items [[texto, passa?],...] ---------- */
function gatekeeper(t0,t1,o){const steps={};o.items.forEach((x,i)=>{steps['item'+(i+1)]=1.5+i*1.7});steps.end=1.8+o.items.length*1.7;const c=sceneClock('porteiro',t0,t1,steps,o.end?steps.end+.6:steps.end,o.at),ic=c&&sceneIcons(c,o.icons,3);if(!ic)return;const L=o.labels;
 dot(c,180,290,ic[0],L[0],.1);const f=dot(c,640,290,ic[1],L[1],.3,{c:OKC,s:180}),d=dot(c,1100,290,ic[2],L[2],.5),a=route(c,'M255 290H545',WHT_,.8,{w:4}),b=route(c,'M735 290H1015',OKC,1,{w:4}),r=route(c,'M530 290C500 430 440 470 330 510','transparent',0);
 o.items.forEach(([text,ok],i)=>{const s=1.5+i*1.7;travel(c,a,text,ok?WHT_:RED_,s,.8,{to:.8});if(ok){travel(c,b,text,OKC,s+.95,.8);ring(c,d,s+1.75)}else{ring(c,f,s+.85,RED_);travel(c,r,text,RED_,s+.9,.8)}});maybePlate(c,o,steps.end,582)}
/* ---------- 11. porta fechada e desvio: icons [quem chama, barreira, ponte, destino], labels (4), sends [pedido, resposta], blocked ---------- */
function detour(t0,t1,o){const c=sceneClock('desvio',t0,t1,{direct:1.6,blocked:2.9,bridge:4.1,through:5.4,back:8,end:9.9},o.end?10.5:10,o.at),ic=c&&sceneIcons(c,o.icons,4);if(!ic)return;const L=o.labels,[ask,reply]=o.sends;
 const a=dot(c,170,290,ic[0],L[0],.1),w=dot(c,640,130,ic[1],L[1],.3,{c:RED_,s:130}),h=dot(c,1110,290,ic[3],L[3],.5),p=route(c,'M255 260C370 160 470 130 560 130',RED_,.9);travel(c,p,ask,WHT_,1.6,1,{to:.9});ring(c,w,2.6,RED_);travel(c,p,o.blocked||'barrado',RED_,2.9,.8,{rev:1,to:.9});
 const v=dot(c,640,440,ic[2],L[2],4.1,{c:OKC,s:140}),q=route(c,'M255 330C360 420 450 440 560 440',OKC,4.6),r=route(c,'M720 440C830 440 930 420 1025 330',OKC,4.6);travel(c,q,ask,WHT_,5.4,1,{from:.32});ring(c,v,6.4);travel(c,r,ask,WHT_,6.6,1);ring(c,h,7.6);
 travel(c,r,reply,AMB,8,.9,{rev:1});travel(c,q,reply,AMB,9,.9,{rev:1,from:.2});ring(c,a,9.9);maybePlate(c,o,9.9,606)}
/* ---------- 12. degrau ou rampa: left/right {title,icons (1 a 3),note}; left anda em saltos, right sobe sem parar ---------- */
function stepsOrRamp(t0,t1,o){const c=sceneClock('degrau ou rampa',t0,t1,{lines:1.4,end:5.7},o.end?6.3:5.5,o.at);if(!c)return;
 [[o.left,330],[o.right,890]].forEach(([s,x])=>{const ic=sceneIcons(c,s.icons,1);if(!ic)return;label(c,x,20,460,s.title,'#fff',.1,{fs:38});ic.forEach((k,i)=>dot(c,x+(i-(ic.length-1)/2)*116,130,k,'',.3+i*.1,{s:92}))});
 route(c,'M110 210V550H550','#7b8b95',.5,{w:4});route(c,'M670 210V550H1110','#7b8b95',.5,{w:4});route(c,'M112 510H255V410H400V310H545',AMB,1.4,{w:9,d:4});route(c,'M672 510L1105 290',OKC,1.4,{w:9,d:4});
 [[310,360,2.9],[455,260,4.2]].forEach(([x,y,at])=>label(c,x,y,220,o.left.note,AMB,at,{fs:25}));label(c,965,460,280,o.right.note,OKC,3,{fs:27});maybePlate(c,o,5.7,586)}
/* ---------- 13. backup que salva: icons [computador, cópia], labels (2), files (3), saved, lost ---------- */
function backupRestore(t0,t1,o){const c=sceneClock('backup',t0,t1,{copy:1.4,crash:4.6,restore:5.6,end:8.2},o.end?8.8:8.3,o.at),ic=c&&sceneIcons(c,o.icons,2);if(!ic)return;const L=o.labels,p=dot(c,280,280,ic[0],L[0],.1,{s:190}),h=dot(c,1000,280,ic[1],L[1],.4,{s:190}),a=route(c,'M385 280H885',WHT_,.8,{w:4});
 o.files.forEach((x,i)=>travel(c,a,x,OKC,1.4+i*.55,1.1));ring(c,h,3.7);label(c,1000,440,300,o.saved,OKC,3.8,{fs:28});const x=mk('','<svg width="190" height="190" viewBox="0 0 100 100"><path d="M20 20 80 80M80 20 20 80" stroke="#ff5a5a" stroke-width="9" stroke-linecap="round"/></svg>',null,{position:'absolute',left:185,top:185,zIndex:7});
 show(x,{opacity:0,scale:1.4},{opacity:1,scale:1},.2,c.w(4.6));ev(c.w(4.6),'hit');label(c,280,440,380,o.lost,RED_,4.8,{fs:28,out:7.6});o.files.forEach((y,i)=>travel(c,a,y,AMB,5.6+i*.55,1.1,{rev:1}));tl.to(x,{opacity:0,duration:.3,immediateRender:false},c.w(7.7));ring(c,p,7.9);maybePlate(c,o,8.2,566)}
