const D=window.D,T=D.T,DUR=D.END,E='power3.out',AMB=window.ESTILO.destaque,OKC=window.ESTILO.positivo,BLU='#4aa3ff';const BLK=D.BLK,CAPS=false;const DROP=[];
/* ---- janelas: animação só em blocos A; pill em A/F; página só em P; nada atravessa bloco (corta no fim do bloco) ---- */
const PZ=BLK.filter(b=>b.k==='P');const IV=[];window.IV=IV;
/* fitA: registra o intervalo da animação (o build monta os blocos A a partir daqui); páginas (P) nunca são atravessadas */
const fitA=(t0,t1,nm)=>{for(const z of PZ){if(t0<z.e&&t1>z.s){if(t0>=z.s-.05){if(z.e-t0<=2.5){t0=z.e+.1}else{DROP.push('DROP '+nm+' @'+t0.toFixed(1));return null}}else t1=Math.min(t1,z.s-.4)}}
  if(t1>D.END-.5)t1=D.END-.5;if(t1-t0<.9){DROP.push('DROP curto '+nm+' @'+t0.toFixed(1));return null}IV.push([+t0.toFixed(2),+(t1+.4).toFixed(2),nm]);return [t0,t1]};
const stubD=()=>document.createElement('div');
const tl=gsap.timeline({paused:true});const EV=[];const ev=(t,n)=>EV.push([+(+t).toFixed(3),n]);
const $=s=>document.querySelector(s);const A=k=>typeof k==='number'?k:T[k];
const mk=(cls,html,parent,css)=>{const d=document.createElement('div');if(cls)d.className=cls;if(html!=null)d.innerHTML=html;for(const [k,v] of Object.entries(css||{})){d.style[k]=(typeof v==='number'&&!/opacity|zIndex|lineHeight|fontWeight/.test(k))?v+'px':v}(parent||$('#hud')).appendChild(d);return d};
const L=n=>`assets/logos/${n}.png`;const DARKL=new Set(['github','wine','apple','steam']);const ITEMS=[];window.ITEMS=ITEMS;const reg=(el,k)=>{ITEMS.push([el,k]);return el};
const im=(n,w,extra='')=>`<img src="${L(n)}" style="width:${w}px;max-height:${w}px;object-fit:contain;${extra}">`;
const TX=(t,s,col)=>`<span style="font:400 ${s||80}px Anton;color:${col||'#fff'}">${t}</span>`;
/* ---------- avatar sempre ---------- */
/* ---------- legendas palavra a palavra ---------- */
const KEY=/^$/;
if(CAPS)(function caps(){const W=D.WORDS;let ch=[],cur=[];
 W.forEach((w,i)=>{cur.push(w);const last=i===W.length-1||(W[i+1].s-w.e>.5);if(/[.,?!]$/.test(w.w)||cur.length>=6||last){ch.push(cur);cur=[]}});
 ch.forEach((c,ci)=>{const box=mk('ant','',null,{position:'absolute',left:130,right:150,bottom:40,textAlign:'center',fontSize:'42px',lineHeight:'1.1',color:'#fff',textShadow:'0 4px 18px #000,0 0 6px #000',whiteSpace:'nowrap',zIndex:9});
  c.forEach(w=>{const sp=document.createElement('span');sp.textContent=w.w.replace(/[.,?!]$/,'')+' ';sp.style.opacity=0;if(KEY.test(w.w.replace(/[^\wÀ-ú%]/g,'')))sp.style.color=AMB;box.appendChild(sp);tl.set(sp,{opacity:1},w.s)});
  gsap.set(box,{opacity:0});const nx=ch[ci+1]?ch[ci+1][0].s-.06:1e9;
  tl.set(box,{opacity:1},c[0].s-.05).set(box,{opacity:0},Math.min(c[c.length-1].e+.28,nx))});
})();
/* ---------- blocos F (vídeo no CapCut): só o selo (pill) é desenhado aqui ---------- */

/* ---------- componentes ---------- */
const LBL_FS=30;window.TXTICON=[];window.FSX=[];window.SMALLICON=[];
/* ph = imagem que ENCHE a bolha. Foto (foto_*, .jpg) preenche e pode cortar; LOGO nunca: encolhe até o desenho inteiro caber no círculo.
   As medidas (raio do desenho, área opaca, tamanho) vêm de engine/logos_medidas.js, gerado por medir_logos.py (o build.py e o mock_gates.sh rodam sozinhos). */
const LM=window.LOGOS_MEDIDAS||{};window.LOGOCUT=[];window.LOGOLOW=[];
const FOTO=(n,ext)=>/^foto_/.test(n)||ext==='jpg';
const FOLGA=.88;const cabe=n=>{const m=LM[n];if(!m)return 1;const [raio,cheio]=m;return raio>1.02?FOLGA/raio:(cheio<.7&&raio>.93?FOLGA/raio:1)};
const ph=(n,ext='png')=>{const ft=FOTO(n,ext),z=ft?1:cabe(n);return `<img src="assets/logos/${n}.${ext}" data-ph="${ft?'foto':'logo'}" data-z="${z.toFixed(3)}" style="width:${(z*100).toFixed(1)}%;height:${(z*100).toFixed(1)}%;object-fit:${ft?'cover':'contain'};${z===1?'border-radius:50%':''}">`};
/* confere a logo dentro da bolha de diâmetro S: arquivo existe, desenho inteiro dentro do círculo, resolução suficiente (saída 1920 = 1,5x) */
const confereLogo=(icon,label,S)=>{const m=icon.match(/assets\/logos\/([^"]+?)\.(png|jpg|svg|webp)"/);if(!m)return;const n=m[1],M=LM[n];if(!M){window.LOGOCUT.push(label+': '+n+' sem medida/arquivo');return}
 if(/data-ph="foto"/.test(icon))return;const D=S-8,lado=/data-ph/.test(icon)?D*+icon.match(/data-z="([\d.]+)"/)[1]:+(icon.match(/width:(\d+)px/)||[0,D])[1];
 if(M[0]*lado>D*1.02)window.LOGOCUT.push(label+': '+n+' ('+Math.round(M[0]*lado)+'px num círculo de '+D+'px)');if(!M[3]&&M[2]<lado*1.5)window.LOGOLOW.push(label+': '+n+' '+M[2]+'px, precisa '+Math.round(lado*1.5))};
/* logo sem contraste com o disco azul (preta, vinho, azul-marinho, verde-oliva) ganha disco claro; medida em sync_images.py */
const discoClaro=icon=>{if(/logos\/(wine|blackberry|harmonyos|samsung|steam|huawei|apple|debian)\.png/.test(icon))return true;const m=icon.match(/assets\/logos\/([^"]+?)\.(png|svg|webp)"/);return !!(m&&LM[m[1]]&&LM[m[1]][4]>=.5)};
function bub(cx,cy,icon,label,t0,t1,col,o){o=o||{};{const S0=o.s||170;confereLogo(icon,label||'?',S0);if(!/<img|<svg/.test(icon))window.TXTICON.push(label);if(o.fs&&o.fs!==LBL_FS)window.FSX.push(label+' fs='+o.fs);o=Object.assign({},o,{fs:LBL_FS});
 if(!/data-ph/.test(icon)){const m=icon.match(/width:(\d+)px/);if(m&&+m[1]<.5*S0)window.SMALLICON.push(label+' '+m[1]+'/'+S0)}}const f=fitA(t0,t1,'bub '+label);if(!f)return stubD();[t0,t1]=f;if(o.strike&&A(o.strike)>t1)o=Object.assign({},o,{strike:null});const S=o.s||170;const d=mk('',`<div style="position:relative;width:${S}px;height:${S}px;border-radius:50%;border:4px solid ${col||'#fff'};background:${discoClaro(icon)?'#eef2f7':'linear-gradient(160deg,#2f5a94,#183056)'};display:flex;align-items:center;justify-content:center;color:#fff;box-shadow:0 0 30px rgba(0,0,0,.5);margin:0 auto;overflow:hidden">${icon}</div><div style="margin-top:14px;text-align:center;line-height:1.1"><span style="display:inline-block;max-width:320px;font:800 ${o.fs||34}px Inter,sans-serif;color:#fff;text-shadow:0 3px 12px #000">${label||''}</span></div>`,null,{position:'absolute',left:cx-170,top:cy-S/2,width:340,zIndex:5});
  if(o.from!=null){gsap.set(d,{x:o.from-cx});tl.to(d,{x:0,duration:.5,ease:'power2.inOut',immediateRender:false},o.at)}reg(d.firstChild,'bub');if(label)reg(d.lastChild.firstChild,'lbl');d._t=[t0,t1];gsap.set(d,{opacity:0,scale:.6});tl.to(d,{opacity:1,scale:1,duration:.5,ease:'back.out(1.7)',immediateRender:false},t0);ev(t0,'pop');
  if(o.strike&&A(o.strike)>=t0){const x=mk('',`<svg width="${S+40}" height="${S+40}" viewBox="0 0 100 100"><path d="M18 18 82 82M82 18 18 82" stroke="#ff3b3b" stroke-width="9" stroke-linecap="round"/></svg>`,d,{position:'absolute',left:170-(S+40)/2,top:-20,zIndex:3});gsap.set(x,{opacity:0});d.firstChild.style.overflow='visible';
    tl.fromTo(x,{opacity:0,scale:1.6},{opacity:1,scale:1,duration:.25,ease:'power4.out',immediateRender:false},A(o.strike));ev(A(o.strike),'hit')}
  tl.to(d,{opacity:0,scale:.92,duration:.35,immediateRender:false},t1);return d}
function arr(x1,x2,y,t0,t1,col){const f=fitA(t0,t1,'arr');if(!f)return;[t0,t1]=f;col=col||'#fff';const l=mk('',null,null,{position:'absolute',left:x1,top:y-3,width:0,height:6,background:col,borderRadius:3,zIndex:5});const h=mk('',null,null,{position:'absolute',left:x2-22,top:y-14,width:0,height:0,borderTop:'14px solid transparent',borderBottom:'14px solid transparent',borderLeft:'22px solid '+col,zIndex:5});gsap.set(h,{opacity:0});
  tl.to(l,{width:x2-x1-18,duration:.6,ease:'power2.inOut',immediateRender:false},t0);tl.to(h,{opacity:1,duration:.1,immediateRender:false},t0+.55);tl.to([l,h],{opacity:0,duration:.35,immediateRender:false},t1)}
function stamp(txt,t0,t1,x,y,col,rot,fs,big){const f=fitA(t0,t1,'stamp '+txt);if(!f)return stubD();[t0,t1]=f;col=col||AMB;const s=mk('ant',txt,null,{position:'absolute',left:x,top:y,fontSize:(fs||46)+'px',color:col,border:'4px solid '+col,padding:'0 22px',borderRadius:8,transform:`rotate(${0}deg)`,background:'rgba(5,11,22,.85)',whiteSpace:'nowrap',zIndex:7});
  gsap.set(s,{opacity:0,scale:1.6});tl.to(s,{opacity:1,scale:1,duration:.25,ease:'power4.out',immediateRender:false},t0);ev(t0,'hit');if(big)ev(t0-.05,'whoosh');tl.to(s,{opacity:0,duration:.3,immediateRender:false},t1);return s}
function card(t0,t1,title,items,x,y,w){const f=fitA(t0,t1,'card '+title);if(!f)return stubD();[t0,t1]=f;items=items.filter(([a,tt])=>{const ok=A(tt)<t1-.5;if(!ok)DROP.push('DROP linha '+a);return ok});const c=mk('',`<div style="font:800 28px Inter,sans-serif;color:#fff;margin-bottom:12px">${title}</div>`,null,{position:'absolute',left:x,top:y,width:w||470,padding:'18px 22px',background:'rgba(10,16,30,.95)',border:'1px solid rgba(255,255,255,.22)',borderRadius:16,zIndex:7});
  reg(c,'card');gsap.set(c,{opacity:0});tl.fromTo(c,{opacity:0,x:60},{opacity:1,x:0,duration:.5,ease:E,immediateRender:false},t0);ev(t0,'pop');tl.to(c,{opacity:0,duration:.35,immediateRender:false},t1);
  items.forEach(([tx,tt],i)=>{const r=mk('',`<span style="flex:0 0 36px;width:36px;height:36px;border-radius:50%;background:${AMB};color:#111;display:flex;align-items:center;justify-content:center;font:800 20px Inter,sans-serif;margin-right:14px">${i+1}</span><span style="line-height:1.15">${tx}</span>`,c,{font:'700 25px Inter,sans-serif',color:'#fff',padding:'9px 0',display:'flex',alignItems:'center'});gsap.set(r,{opacity:0});tl.to(r,{opacity:1,duration:.3,immediateRender:false},A(tt));ev(A(tt),'tick')});return c}
function txt(t0,t1,html,x,y,css){const f=fitA(t0,t1,'txt '+html.replace(/<[^>]+>/g,'').slice(0,30));if(!f)return stubD();[t0,t1]=f;const d=mk('',html,null,Object.assign({position:'absolute',left:x,top:y,font:'800 34px Inter,sans-serif',color:'#fff',textShadow:'0 3px 12px #000',zIndex:6,whiteSpace:'nowrap'},css||{}));gsap.set(d,{opacity:0});
  tl.fromTo(d,{opacity:0,y:16},{opacity:1,y:0,duration:.4,ease:E,immediateRender:false},t0);tl.to(d,{opacity:0,duration:.3,immediateRender:false},t1);return d}
function typeIn(el,s,t0,dur){const o={n:0};tl.to(o,{n:s.length,duration:dur,ease:'none',immediateRender:false,onUpdate:()=>{el.textContent=s.slice(0,Math.round(o.n))}},t0)}
function bar(t0,t1,x,y,w,label,val,fill,col,pct){const f=fitA(t0,t1,'bar');if(!f)return;[t0,t1]=f;const b=mk('',`<div style="display:flex;justify-content:space-between;align-items:baseline;width:${w}px;margin-bottom:10px"><span style="font:800 28px Inter,sans-serif">${label}</span><span class="ant" style="font-size:44px;color:#fff">${val}</span></div><div style="width:${w}px;height:44px;border:3px solid rgba(255,255,255,.5);border-radius:10px;background:rgba(10,16,30,.9);position:relative;overflow:hidden"><i style="display:block;height:100%;width:0;background:${col}"></i></div>`,null,{position:'absolute',left:x,top:y,zIndex:6});gsap.set(b,{opacity:0});
  tl.to(b,{opacity:1,duration:.3,immediateRender:false},t0);tl.to(b.querySelector('i'),{width:(pct*100)+'%',duration:1.2,ease:'power2.out',immediateRender:false},t0+.2);tl.to(b,{opacity:0,duration:.3,immediateRender:false},t1)}
/* ---------- página com marca-texto (estilo G1: uma cor só, anima da esquerda p/ direita) ---------- */
function page(b){const P=D.PAGES[b.page];const k=1280/1920;const w=mk('',null,null,{position:'absolute',inset:0,zIndex:6,overflow:'hidden',background:'#fff'});gsap.set(w,{opacity:0});
  const cam=mk('',null,w,{position:'absolute',inset:0,transformOrigin:'0 0'});const im_=document.createElement('img');im_.src='../pages/'+b.page+'.png';im_.style.cssText='width:1280px;height:720px;display:block';cam.appendChild(im_);
  /* a aproximação vem pronta do page_camera.py: nunca corta texto nos lados nem tira um marca-texto da tela */
  const c=b.cam||{z:1,x:0,y:0};tl.fromTo(cam,{scale:1,x:0,y:0},{scale:c.z,x:c.x,y:c.y,duration:b.e-b.s,ease:'power1.inOut',immediateRender:false},b.s);
  tl.fromTo(w,{opacity:0},{opacity:1,duration:.18,immediateRender:false},b.s);tl.to(w,{opacity:0,duration:.15,immediateRender:false},b.e-.15);ev(b.s,'whoosh');
  b.marks.forEach(m=>{const mk_=P.marks[m.i];if(!mk_)return;mk_.rects.forEach(([x,y,ww,hh],j)=>{const d=mk('',null,cam,{position:'absolute',left:x*k-4,top:y*k-2,width:0,height:hh*k+4,background:'rgba(255,196,0,.58)',mixBlendMode:'multiply',borderRadius:3});
    tl.to(d,{width:ww*k+8,duration:.55,ease:'power2.inOut',immediateRender:false},m.t+j*.5)});ev(m.t,'tick')})}
BLK.filter(b=>b.k==='P').forEach(page);
/* ---------- avatar (kit) ---------- */
(function(){const dur=10;gsap.set('#av',{opacity:1});const kit=window.ESTILO.avatar;if(kit.gira)tl.to('#av .ring',{rotation:360,duration:dur,ease:'none'},0);if(kit.flutua)tl.to('#av',{y:-5,duration:1.25,ease:'sine.inOut',yoyo:true,repeat:7},0)})();
/* ---------- helpers centralizados (sem desalinhar selo e texto) ---------- */
function cstamp(txt,t0,t1,y,col,rot,fs,big){const f=fitA(t0,t1,'stamp '+txt);if(!f)return stubD();[t0,t1]=f;col=col||AMB;const w=mk('',null,null,{position:'absolute',left:0,top:y,width:1280,display:'flex',justifyContent:'center',zIndex:7});
  const s=mk('ant',txt,w,{fontSize:(fs||46)+'px',color:col,border:'4px solid '+col,padding:'0 22px',borderRadius:8,transform:`rotate(${0}deg)`,background:'rgba(5,11,22,.9)',whiteSpace:'nowrap'});
  reg(s,'stamp');w._t=[t0,t1];s._w=w;gsap.set(w,{opacity:0});gsap.set(s,{scale:1.6});tl.to(w,{opacity:1,duration:.2,immediateRender:false},t0);tl.to(s,{scale:1,duration:.25,ease:'power4.out',immediateRender:false},t0);ev(t0,'hit');if(big)ev(t0-.05,'whoosh');tl.to(w,{opacity:0,duration:.3,immediateRender:false},t1);return w}
/* Cola uma animação na seguinte quando o vão entre elas é curto demais para um clipe (GAP_MAX, em segundos): a peça que sairia
   fica na tela até perto da próxima. Chamada no rodapé, depois de todas as cenas. Vão com print de página no meio fica como está */
const GAP_MAX=2.5;
function glueScenes(){const order=[...IV].sort((a,b)=>a[0]-b[0]);let end=0;const tweens=tl.getChildren(true,true,false);
  for(const scene of order){const gap=scene[0]-end;
    if(end&&gap>.5&&gap<GAP_MAX&&!PZ.some(z=>z.s<scene[0]&&z.e>end)){const leave=end-.4,shift=scene[0]-.35-leave;
      for(const w of tweens)if(w.vars.opacity===0&&w.duration()>0&&Math.abs(w.startTime()-leave)<.06)w.startTime(w.startTime()+shift);
      for(const other of IV)if(Math.abs(other[1]-end)<.06)other[1]=+(scene[0]).toFixed(2)}
    end=Math.max(end,scene[1])}}
/* Correção de fala, como em conversa: *palavra certa. o.icon põe um emoji grande ao lado (um por vídeo, senão DROP); o.y muda a altura */
let emojisUsados=0;
function correction(t0,t1,text,o){o=o||{};const f=fitA(t0,t1,'correção '+text);if(!f)return stubD();[t0,t1]=f;const w=mk('',null,null,{position:'absolute',left:0,top:o.y||488,width:1280,display:'flex',justifyContent:'center',alignItems:'center',gap:'34px',zIndex:7});w._t=[t0,t1];
  const s=mk('',`<span style="color:${AMB}">*</span>${text}`,w,{font:'700 92px/1.2 JBM,monospace',color:'#fff',background:'#0a101e',border:'5px solid '+AMB,borderRadius:18,padding:'6px 40px',whiteSpace:'nowrap'});reg(s,'card');
  gsap.set(w,{opacity:0});gsap.set(s,{scale:.4});tl.to(w,{opacity:1,duration:.12,immediateRender:false},t0);tl.to(s,{scale:1,duration:.4,ease:'back.out(2)',immediateRender:false},t0);ev(t0,'pop');
  if(o.icon&&++emojisUsados>1)DROP.push('correção '+text+': só um emoji grande por vídeo');
  if(o.icon){const e=mk('',`<div style="width:190px;height:190px">${ph(o.icon)}</div>`,w,{});reg(e,'card');gsap.set(e,{scale:0});tl.to(e,{scale:1,duration:.45,ease:'back.out(2.2)',immediateRender:false},t0+.35);ev(t0+.35,'pop');
    for(let i=0;i<4;i++)tl.to(e,{rotation:i%2?-7:7,duration:.16,ease:'sine.inOut',immediateRender:false},t0+.9+i*.16);tl.to(e,{rotation:0,duration:.16,immediateRender:false},t0+1.54)}
  tl.to(w,{opacity:0,duration:.3,immediateRender:false},t1);return w}
function ctxt(t0,t1,html,y,css){const f=fitA(t0,t1,'txt '+html.replace(/<[^>]+>/g,'').slice(0,30));if(!f)return stubD();[t0,t1]=f;const w=mk('',null,null,{position:'absolute',left:0,top:y,width:1280,display:'flex',justifyContent:'center',zIndex:6});
  reg(mk('',html,w,Object.assign({font:'800 36px Inter,sans-serif',color:'#fff',textShadow:'0 3px 12px #000',textAlign:'center',whiteSpace:'nowrap'},css||{})),'txt').parentNode._t=[t0,t1];gsap.set(w,{opacity:0});
  tl.fromTo(w,{opacity:0,y:16},{opacity:1,y:0,duration:.4,ease:E,immediateRender:false},t0);tl.to(w,{opacity:0,duration:.3,immediateRender:false},t1);return w}
/* ================= KIT LISTA — colocação, capa de vídeo do canal e linha de etapas ================= */
/* place: carimbo da posição + logo grande + nome */
function place(pos,logo,name,t0,t1,col){cstamp(pos,t0,t1,70,col||AMB,0,72,1);return bub(640,360,ph(logo),name,t0+.15,t1,col||'#fff',{s:270})}
/* vthumb: capa de um vídeo do próprio canal (engine/assets/logos/foto_*.jpg, 1280x720) com o título embaixo */
function vthumb(img,title,t0,t1){const f=fitA(t0,t1,'capa '+title);if(!f)return stubD();[t0,t1]=f;
 const c=mk('',`<img src="assets/logos/${img}.jpg" style="display:block;width:720px;height:405px;object-fit:cover;border-radius:12px"><div style="font:800 30px/1.2 Inter,sans-serif;color:#fff;margin-top:16px;text-align:center">${title}</div>`,null,{position:'absolute',left:260,top:70,width:760,padding:'20px',background:'rgba(10,16,30,.97)',border:'3px solid #fff',borderRadius:18,zIndex:6});
 reg(c,'card');gsap.set(c,{opacity:0,scale:.92});tl.to(c,{opacity:1,scale:1,duration:.45,ease:'back.out(1.4)',immediateRender:false},t0);ev(t0,'pop');tl.to(c,{opacity:0,duration:.35,immediateRender:false},t1);return c}
/* steps: caixas de texto em linha, ligadas por setas; [[texto, instante, cor, risca?], ...]. o.logo põe a logo ao lado do título */
function steps(t0,t1,y,title,items,o){o=o||{};const f=fitA(t0,t1,'etapas '+title);if(!f)return stubD();[t0,t1]=f;const n=items.length,w=o.w||(n>3?210:300),g=o.g||(n>3?56:90),h=o.h||120,x0=640-(n*w+(n-1)*g)/2;
 if(title){const d=mk('ant',(o.logo?`<img src="${L(o.logo)}" style="width:64px;height:64px;object-fit:contain;vertical-align:middle;margin-right:18px">`:'')+`<span style="vertical-align:middle">${title}</span>`,null,{position:'absolute',left:140,width:1000,top:y-84,textAlign:'center',fontSize:'46px',lineHeight:1,color:o.col||'#fff',textShadow:'0 3px 12px #000',zIndex:6});reg(d,'txt');gsap.set(d,{opacity:0});tl.to(d,{opacity:1,duration:.3,immediateRender:false},t0);tl.to(d,{opacity:0,duration:.3,immediateRender:false},t1)}
 items.forEach(([tx,tt,col,risca],i)=>{const x=x0+i*(w+g);if(tt>t1-.6){DROP.push('DROP etapa '+tx);return}const d=mk('',`<span>${tx}</span>`,null,{position:'absolute',left:x,top:y,width:w,height:h,display:'flex',alignItems:'center',justifyContent:'center',textAlign:'center',font:'800 30px/1.15 Inter,sans-serif',color:'#fff',background:'rgba(10,16,30,.95)',border:'4px solid '+(col||'#fff'),borderRadius:16,padding:'0 12px',zIndex:6});
  reg(d,'card');gsap.set(d,{opacity:0,scale:.8});tl.to(d,{opacity:1,scale:1,duration:.35,ease:'back.out(1.6)',immediateRender:false},tt);ev(tt,'pop');tl.to(d,{opacity:0,duration:.3,immediateRender:false},t1);if(i>0)arr(x-g+8,x-8,y+h/2,tt-.1,t1,'#fff');
  if(risca!=null){const X=mk('',`<svg width="110" height="110" viewBox="0 0 100 100"><path d="M18 18 82 82M82 18 18 82" stroke="#ff3b3b" stroke-width="11" stroke-linecap="round"/></svg>`,d,{position:'absolute',left:w/2-59,top:h/2-59});gsap.set(X,{opacity:0});tl.fromTo(X,{opacity:0,scale:1.6},{opacity:1,scale:1,duration:.25,ease:'power4.out',immediateRender:false},risca);ev(risca,'hit')}})}
/* ================= KIT TECLADO — teclas grandes que afundam na fala, e a parte do teclado ABNT2 com uma tecla em destaque =================
   keys(t0,t1,y,['Ctrl','R'],instanteDoAperto,{x:640,sub:'legenda'})   abnt(t0,t1,y,'\\ |',instante,'legenda') */
/* aparência de uma tecla solta */
const KEYCAP={background:'#f3f5f8',color:'#10151f',border:'3px solid #ffffff',borderBottom:'12px solid #a9b2c0',borderRadius:18,display:'flex',alignItems:'center',justifyContent:'center'};
/* seta desenhada para as teclas de direção: SETA(0) direita, SETA(-90) cima */
const SETA=g=>`<svg width="58" height="58" viewBox="0 0 24 24" style="transform:rotate(${g}deg)"><path d="M3 12H20M13 5l7 7-7 7" fill="none" stroke="#10151f" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
/* combinação de teclas, centralizada em o.x; todas afundam juntas em `at` */
function keys(t0,t1,y,names,at,o){o=o||{};const f=fitA(t0,t1,'teclas '+names.join('+'));if(!f)return stubD();[t0,t1]=f;const x=o.x||640;
 const w=mk('',null,null,{position:'absolute',left:x-230,top:y,width:460,zIndex:6}),row=mk('',null,w,{display:'flex',justifyContent:'center',alignItems:'center',gap:18,height:140});
 names.forEach((n,i)=>{if(i)mk('','+',row,{font:'800 54px Inter,sans-serif',color:'#fff'});const k=mk('',n,row,Object.assign({},KEYCAP,{height:126,minWidth:126,padding:'0 30px',font:'800 54px Inter,sans-serif'}));reg(k,'card');
  if(at<t1-.4){tl.to(k,{y:9,background:AMB,borderBottomWidth:'3px',duration:.12,immediateRender:false},at);tl.to(k,{y:0,background:'#f3f5f8',borderBottomWidth:'12px',duration:.2,immediateRender:false},at+.45)}});
 if(at<t1-.4)ev(at,'tick');if(o.sub)reg(mk('',`<span>${o.sub}</span>`,w,{textAlign:'center',marginTop:18,font:'800 32px Inter,sans-serif',color:'#fff',textShadow:'0 3px 12px #000'}).firstChild,'txt');
 w._t=[t0,t1];gsap.set(w,{opacity:0,scale:.85});tl.to(w,{opacity:1,scale:1,duration:.35,ease:'back.out(1.6)',immediateRender:false},t0);ev(t0,'pop');tl.to(w,{opacity:0,duration:.3,immediateRender:false},t1);return w}
/* três fileiras do teclado brasileiro (ABNT2): a tecla pedida acende em `at` */
const ABNT=[[['Tab',1.5],'Q','W','E','R','T','Y','U','I','O','P','´','[',['Enter',1.5]],[['Caps',1.75],'A','S','D','F','G','H','J','K','L','Ç','~',']',['Enter',1.25]],[['Shift',1.25],'\\ |','Z','X','C','V','B','N','M',',','.',';','/',['Shift',2.75]]];
function abnt(t0,t1,y,key,at,sub){const f=fitA(t0,t1,'teclado');if(!f)return stubD();[t0,t1]=f;const U=64,w=mk('',null,null,{position:'absolute',left:140,top:y,width:1000,padding:'22px 20px',background:'#101828',border:'3px solid #fff',borderRadius:18,zIndex:6});reg(w,'card');
 let hit=null;ABNT.forEach(r=>{const row=mk('',null,w,{display:'flex',justifyContent:'center',gap:6,marginBottom:8});r.forEach(c=>{const [n,u]=Array.isArray(c)?c:[c,1];const k=mk('',n,row,Object.assign({},KEYCAP,{width:U*u-6,height:74,borderRadius:10,borderBottomWidth:'6px',background:'#2a3650',color:'#dfe6f1',border:'2px solid #465473',font:`700 ${n.length>3?17:24}px Inter,sans-serif`,whiteSpace:'nowrap'}));if(n===key)hit=k})});
 if(!hit)DROP.push('DROP teclado: tecla não achada '+key);else{tl.to(hit,{background:AMB,color:'#10151f',scale:1.25,duration:.3,ease:'back.out(2)',immediateRender:false},at);ev(at,'tick')}
 if(sub)mk('',sub,w,{textAlign:'center',marginTop:16,font:'800 32px Inter,sans-serif',color:'#fff'});
 gsap.set(w,{opacity:0,y:24});tl.to(w,{opacity:1,y:0,duration:.4,ease:E,immediateRender:false},t0);ev(t0,'pop');tl.to(w,{opacity:0,duration:.3,immediateRender:false},t1);return w}
/* ================= KIT MECANISMO — mostra COMO algo funciona: dois nós, um fio, pílulas que vão e voltam, painel que troca =================
   nós: bub(270,250,...) e bub(1010,250,...); fio: wire(365,915,250,t0,t1); pílula: fly('200: tudo certo',830,450,200,t0,1.4,cor) (50 px acima do fio)
   painel: swap(t0,t1,x,y,largura,'Título',[[instante,'texto',cor],...],fonte); batimentos: beats(t0,t1,y,quantos,instanteDaQueda) */
/* pílula que viaja de um lado ao outro, acima da linha dos nós */
function fly(txt,x1,x2,y,at,dur,col){const f=fitA(at,at+dur+.5,'pilula '+txt);if(!f)return;const d=mk('',txt,null,{position:'absolute',left:0,top:y-26,padding:'8px 20px',borderRadius:30,background:'#0a101e',border:'3px solid '+col,font:'700 26px/1.2 JBM,monospace',color:col,whiteSpace:'nowrap',zIndex:8});
 gsap.set(d,{xPercent:-50,x:x1,opacity:0});tl.to(d,{opacity:1,duration:.2,immediateRender:false},at);tl.to(d,{x:x2,duration:dur,ease:'power1.inOut',immediateRender:false},at);tl.to(d,{opacity:0,duration:.25,immediateRender:false},at+dur+.2);ev(at,'tick')}
/* linha pontilhada entre dois nós */
function wire(x1,x2,y,t0,t1,col){const f=fitA(t0,t1,'fio');if(!f)return;[t0,t1]=f;const d=mk('',null,null,{position:'absolute',left:x1,top:y-2,width:x2-x1,height:0,borderTop:'4px dashed '+(col||'#8a94a6'),zIndex:4});gsap.set(d,{opacity:0});tl.to(d,{opacity:1,duration:.4,immediateRender:false},t0);tl.to(d,{opacity:0,duration:.3,immediateRender:false},t1)}
/* painel opaco com título e um texto grande que pode trocar: [[instante, html, cor], ...] */
function swap(t0,t1,x,y,w,title,steps_,fs){const f=fitA(t0,t1,'painel '+title);if(!f)return stubD();[t0,t1]=f;const c=mk('',`<div style="font:800 26px Inter,sans-serif;color:#aeb9c9;margin-bottom:10px;text-align:center">${title}</div><div class="v" style="position:relative;height:${(fs||34)*1.35}px"></div>`,null,{position:'absolute',left:x-w/2,top:y,width:w,padding:'16px 18px',background:'rgba(10,16,30,.97)',border:'3px solid #fff',borderRadius:16,zIndex:6});reg(c,'card');gsap.set(c,{opacity:0,scale:.9});tl.to(c,{opacity:1,scale:1,duration:.4,ease:'back.out(1.4)',immediateRender:false},t0);tl.to(c,{opacity:0,duration:.3,immediateRender:false},t1);ev(t0,'pop');
 steps_.forEach(([at,h,col],i)=>{const v=mk('',h,c.querySelector('.v'),{position:'absolute',left:0,right:0,top:0,textAlign:'center',font:`700 ${fs||34}px/1.3 JBM,monospace`,color:col||'#fff',whiteSpace:'nowrap'});gsap.set(v,{opacity:0});if(at>=t1-.4){DROP.push('DROP painel '+h);return}tl.set(v,{opacity:1},Math.max(at,t0));if(steps_[i+1])tl.set(v,{opacity:0},steps_[i+1][0]);if(i)ev(at,'tick')});return c}
/* faixa de batimentos do monitor: verde no ar, vermelho fora */
function beats(t0,t1,y,n,downAt,ok,bad){const f=fitA(t0,t1,'batimentos');if(!f)return;[t0,t1]=f;const w=mk('',null,null,{position:'absolute',left:340,top:y,width:600,height:60,display:'flex',justifyContent:'space-between',zIndex:6});reg(w,'txt');gsap.set(w,{opacity:0});tl.set(w,{opacity:1},t0);const st=(t1-t0-.6)/n;
 for(let i=0;i<n;i++){const at=t0+i*st,b=mk('',null,w,{width:600/n-8,height:60,borderRadius:8,background:at>=downAt?(bad||'#ff4a4a'):(ok||OKC)});gsap.set(b,{opacity:0,scaleY:.3});tl.to(b,{opacity:1,scaleY:1,duration:.2,immediateRender:false},at)}tl.to(w,{opacity:0,duration:.3,immediateRender:false},t1)}
/* ================= KIT ROUNDS (ringue/versus) — mesmo padrão visual do webdoc =================
   SIDE(logo,nome,cor) · roundCard · verdict (placar corrente + selo reto + vencedor em destaque) · scoreStrip · vsBadge
   Regras: carimbo SEMPRE reto; sem brilho colorido translúcido; logo oficial (ph) dentro de disco; nada sobreposto; centrado. */
const SIDE=(logo,name,col)=>({logo,name,col});
const DISC=(S,sz,dim)=>`<div style="width:${sz}px;height:${sz}px;border-radius:50%;border:5px solid ${S.col};overflow:hidden;background:linear-gradient(160deg,#2f5a94,#183056);box-shadow:0 0 30px rgba(0,0,0,.5);${dim?'filter:brightness(.4) saturate(.6);':''}">${ph(S.logo)}</div>`;
function roundCard(n,title,sub,A,B,t0,t1){const f=fitA(t0,t1,'round '+n);if(!f)return stubD();[t0,t1]=f;
 const w=mk('',null,null,{position:'absolute',inset:0,zIndex:6});w._t=[t0,t1];
 const side=(S,cx)=>{const d=mk('',DISC(S,190)+`<div class="ant" style="margin-top:16px;font-size:40px;color:${S.col};white-space:nowrap">${S.name}</div>`,w,{position:'absolute',left:cx-170,top:200,width:340,display:'flex',flexDirection:'column',alignItems:'center'});reg(d.firstChild,'bub');reg(d.lastChild,'txt');return d};
 const a=side(A,250),b=side(B,1030);
 const c=mk('',`<div class="ant" style="font-size:150px;line-height:1;color:#fff;white-space:nowrap">ROUND ${n}</div><div style="font:800 40px Inter,sans-serif;color:${AMB};margin-top:6px;white-space:nowrap">${title}</div>${sub?`<div style="font:600 28px Inter,sans-serif;color:#fff;margin-top:6px;white-space:nowrap">${sub}</div>`:''}`,w,{position:'absolute',left:340,top:170,width:600,display:'flex',flexDirection:'column',alignItems:'center',textShadow:'0 4px 14px #000'});
 reg(c.children[0],'txt');reg(c.children[1],'txt');if(c.children[2])reg(c.children[2],'txt');
 gsap.set(w,{opacity:0});gsap.set(a,{x:-80});gsap.set(b,{x:80});gsap.set(c,{scale:.7});
 tl.to(w,{opacity:1,duration:.25,immediateRender:false},t0);tl.to(a,{x:0,duration:.5,ease:E,immediateRender:false},t0);tl.to(b,{x:0,duration:.5,ease:E,immediateRender:false},t0);tl.to(c,{scale:1,duration:.5,ease:'back.out(1.6)',immediateRender:false},t0);
 ev(t0,'hit');ev(t0-.05,'whoosh');tl.to(w,{opacity:0,duration:.3,immediateRender:false},t1);return w}
/* verdict: placar corrente (scoreA x scoreB), vencedor em destaque ('A'|'B'|'='), selo reto embaixo */
function verdict(rn,rname,A,B,sa,sb,win,label,t0,t1){const f=fitA(t0,t1,'verdict '+rn);if(!f)return stubD();[t0,t1]=f;
 const w=mk('',null,null,{position:'absolute',inset:0,zIndex:6});w._t=[t0,t1];
 mk('',`ROUND ${rn} · ${rname}`,w,{position:'absolute',left:0,width:1280,top:120,textAlign:'center',font:'800 34px Inter,sans-serif',color:AMB,textShadow:'0 3px 12px #000'});reg(w.lastChild,'txt');
 const box=(S,cx,dim,sc)=>{const d=mk('',DISC(S,150,dim)+`<div class="ant" style="margin-top:12px;font-size:34px;color:${S.col};white-space:nowrap;${dim?'opacity:1;filter:brightness(.7)':''}">${S.name}</div>`,w,{position:'absolute',left:cx-170,top:190,width:340,display:'flex',flexDirection:'column',alignItems:'center'});reg(d.firstChild,'bub');reg(d.lastChild,'txt');
  const n=mk('ant',String(sc),w,{position:'absolute',left:cx<640?470:700,top:215,width:110,textAlign:'center',fontSize:'120px',lineHeight:1,color:dim?'#8a94a6':'#fff',textShadow:'0 4px 14px #000'});reg(n,'txt');return d};
 box(A,250,win==='B',sa);box(B,1030,win==='A',sb);
 mk('ant','×',w,{position:'absolute',left:590,top:228,width:100,textAlign:'center',fontSize:'90px',color:'#fff',textShadow:'0 4px 14px #000'});reg(w.lastChild,'txt');
 const col=win==='A'?A.col:win==='B'?B.col:AMB;const txt=win==='A'?'PONTO: '+A.name:win==='B'?'PONTO: '+B.name:'EMPATE';
 const sw=mk('',null,w,{position:'absolute',left:0,top:410,width:1280,display:'flex',justifyContent:'center'});const s=mk('ant',label||txt,sw,{fontSize:'58px',color:col,border:'4px solid '+col,padding:'0 24px',borderRadius:8,background:'rgba(5,11,22,.92)',whiteSpace:'nowrap'});reg(s,'stamp');
 gsap.set(w,{opacity:0});gsap.set(s,{scale:1.6});tl.to(w,{opacity:1,duration:.25,immediateRender:false},t0);tl.to(s,{scale:1,duration:.25,ease:'power4.out',immediateRender:false},t0+.3);ev(t0+.3,'hit');tl.to(w,{opacity:0,duration:.3,immediateRender:false},t1);return w}
/* placar final: uma carta por round (nome + vencedor), preenchidas conforme a fala */
function scoreStrip(rows,t0,t1,y){const f=fitA(t0,t1,'strip');if(!f)return stubD();[t0,t1]=f;y=y||230;const n=rows.length,cw=206,gap=14,x0=640-(n*cw+(n-1)*gap)/2;
 const w=mk('',null,null,{position:'absolute',inset:0,zIndex:6});w._t=[t0,t1];gsap.set(w,{opacity:0});tl.to(w,{opacity:1,duration:.3,immediateRender:false},t0);tl.to(w,{opacity:0,duration:.3,immediateRender:false},t1);
 rows.forEach((r,i)=>{const S=r.win;const c=mk('',`<div style="font:800 24px Inter,sans-serif;color:${AMB}">ROUND ${i+1}</div><div style="font:800 24px Inter,sans-serif;color:#fff;margin:6px 0 14px;white-space:nowrap">${r.name}</div><div class="win" style="height:96px;display:flex;align-items:center;justify-content:center">${S?`<div style="width:90px;height:90px;border-radius:50%;border:4px solid ${S.col};overflow:hidden;background:linear-gradient(160deg,#2f5a94,#183056)">${ph(S.logo)}</div>`:`<span class="ant" style="font-size:54px;color:${r.q?'#8a94a6':AMB}">${r.q?'?':'='}</span>`}</div>`,w,{position:'absolute',left:x0+i*(cw+gap),top:y,width:cw,padding:'14px 8px',textAlign:'center',background:'rgba(10,16,30,.95)',border:'2px solid '+(S?S.col:AMB),borderRadius:16});reg(c,'card');
  const win=c.querySelector('.win');if(r.t!=null){gsap.set(win,{opacity:0,scale:.5});tl.to(win,{opacity:1,scale:1,duration:.4,ease:'back.out(1.7)',immediateRender:false},A(r.t));ev(A(r.t),'pop')}});return w}
/* ================= KIT TERMINAL (v2) — a janela já abre no TAMANHO MÁXIMO e nunca muda; os comandos vão entrando e, quando passam da altura, o texto ROLA (com barra lateral) =================
   term(t0,t1,{title,col,prompt,lines:[...]})   ou   pages:[{lines:[...]}] (páginas são emendadas na mesma sessão; `limpa:1` na página = comando clear)
   linha: {t,cmd|out|cm, c:'ok|warn|err|dim', mk:'trecho'|[..], mt:tempo|[..]}
   Padrão 980x560 em (150,60): livra o avatar. Lado a lado: x:50/x:660,w:570,fs:21 (mesma altura nos dois). `h` só para caso especial.
   Regras: opaca, sem brilho colorido; linha maior que a janela vira DROP (o check.mjs falha); terminal com menos de 480 px de altura falha no gate. */
window.TERMS=[];
function term(t0,t1,o){const f=fitA(t0,t1,'terminal '+(o.title||''));if(!f)return stubD();[t0,t1]=f;
 const fs=o.fs||26,lh=Math.round(fs*1.5),w=o.w||980,x=o.x==null?(1280-w)/2:o.x,y=o.y==null?60:o.y,h=o.h||560,col=o.col||'#fff',bar=Math.round(fs*1.75),bodyH=h-bar-6,pad=14,vis=Math.floor((bodyH-2*pad)/lh),maxc=Math.floor((w-84)/(fs*.6));
 window.TERMS.push([o.title||'',h]);
 const prompt=o.prompt||'deploy@servidor:~$ ';const C={ok:OKC,warn:AMB,err:'#ff6b6b',dim:'#8a94a6'};
 const esc=s=>s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
 const win=mk('',null,null,{position:'absolute',left:x,top:y,width:w,height:h,background:'#0b1220',border:'3px solid '+col,borderRadius:14,overflow:'hidden',zIndex:7,boxShadow:'0 8px 24px rgba(0,0,0,.6)'});reg(win,'card');win._t=[t0,t1];
 const dot=c=>`<span style="width:14px;height:14px;border-radius:50%;background:${c};display:inline-block"></span>`;
 mk('',`${dot('#ff5f57')}${dot('#febc2e')}${dot('#28c840')}<span style="flex:1;text-align:center;margin-right:52px;font:600 ${Math.round(fs*.68)}px Inter,sans-serif;color:#aeb9c9">${esc(o.title||'terminal')}</span>`,win,{display:'flex',alignItems:'center',gap:10,height:bar,padding:'0 16px',background:'#1b2638'});
 const body=mk('',null,win,{position:'relative',height:bodyH,overflow:'hidden',font:`400 ${fs}px JBM,monospace`,color:'#e6edf7'});
 const view=mk('',null,body,{position:'absolute',left:22,right:34,top:pad,height:vis*lh,overflow:'hidden'}),inner=mk('',null,view,{position:'absolute',left:0,right:0,top:0});  // só linhas inteiras aparecem
 gsap.set(win,{opacity:0});tl.to(win,{opacity:1,duration:.3,ease:E,immediateRender:false},t0);ev(t0,'pop');tl.to(win,{opacity:0,duration:.3,immediateRender:false},t1);
 const P=o.pages||[{lines:o.lines}],LN=[];P.forEach((pg,pi)=>pg.lines.forEach((l,i)=>LN.push(Object.assign({clr:i===0&&pi>0&&pg.limpa},l))));
 const n=LN.length,trk=bodyH-16;let rail=null,thumb=null;
 if(n>vis){rail=mk('',null,body,{position:'absolute',right:8,top:8,width:10,height:trk,borderRadius:5,background:'#1b2638'});thumb=mk('',null,rail,{position:'absolute',left:0,top:0,width:10,height:trk,borderRadius:5,background:'#7f8da3'})}
 let base=0,off=0,prev=0;
 LN.forEach((l,i)=>{const raw=l.cmd||l.out||l.cm||'';if(raw.length+(l.cmd?prompt.length:0)>maxc)DROP.push('DROP terminal: linha longa ('+(raw.length+(l.cmd?prompt.length:0))+'>'+maxc+') '+raw.slice(0,30));
  let tt=Math.min(A(l.t),t1-.7);if(i>0)tt=Math.max(tt,prev+.12);const nxt=LN[i+1]?Math.max(A(LN[i+1].t),tt+.2):t1;
  if(l.clr)base=i;const alvo=Math.max(base,i+1-vis);
  if(alvo!==off){const d=l.clr?.01:.25;tl.to(inner,{y:-alvo*lh,duration:d,ease:'power2.out',immediateRender:false},Math.max(t0,tt-(l.clr?0:.1)));off=alvo}
  if(thumb){const tot=i+1,hh=tot<=vis?trk:Math.max(40,trk*vis/tot),top=tot<=vis?0:trk-hh;tl.to(thumb,{height:hh,top,duration:.25,ease:'power2.out',immediateRender:false},Math.max(t0,tt-.1))}
  let hx=esc(raw);[].concat(l.mk||[]).forEach(m=>{const e=esc(m);if(!hx.includes(e))DROP.push('DROP terminal: marca-texto não achado: '+m);hx=hx.replace(e,`<span class="m" style="border-radius:4px;padding:0 3px;margin:0 -3px;background:linear-gradient(#ffc400,#ffc400) no-repeat left center/0% 100%">${e}</span>`)});
  const cc=l.c?C[l.c]:(l.cm?C.dim:'#e6edf7');
  const ln=mk('',l.cmd?`<span style="color:${OKC};font-weight:700">${esc(prompt)}</span><span class="ty" style="display:inline-block;clip-path:inset(0 100% 0 0);white-space:pre">${hx}</span><span class="cur" style="color:#fff;opacity:0">█</span>`:`<span style="color:${cc}">${hx}</span>`,inner,{height:lh,lineHeight:lh+'px',whiteSpace:'pre'});
  gsap.set(ln,{opacity:0});tl.set(ln,{opacity:1},tt);let dur=0;
  if(l.cmd){const k=Math.max(1,raw.length);dur=Math.min(.05*k+.15,2.2);tl.to(ln.querySelector('.ty'),{clipPath:'inset(0 0% 0 0)',duration:dur,ease:'steps('+k+')',immediateRender:false},tt);ev(tt,'tick');
   const cur=ln.querySelector('.cur');tl.set(cur,{opacity:1},tt+dur);tl.set(cur,{opacity:0},Math.max(nxt,tt+dur+.05))}
  prev=tt+(l.cmd?dur*.6:0);
  ln.querySelectorAll('.m').forEach((m,k)=>{const mt=[].concat(l.mt==null?[]:l.mt)[k];const tm=Math.max(tt+dur*.8,Math.min(mt!=null?A(mt):tt+dur+.35+k*.6,t1-.6));tl.to(m,{backgroundSize:'100% 100%',color:'#111',duration:.5,ease:'power2.inOut',immediateRender:false},tm);if(k===0)ev(tm,'tick')})});
 return win}
