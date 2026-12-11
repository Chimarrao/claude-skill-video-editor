const D=window.D,T=D.T,DUR=D.END,E='power3.out',AMB='#ffb000',BLU='#4aa3ff';const BLK=D.BLK,CAPS=false;const DROP=[];
/* ---- janelas: animação só em blocos A; pill em A/F; página só em P; nada atravessa bloco (corta no fim do bloco) ---- */
const blk=t=>BLK.find(b=>t>=b.s-1e-3&&t<b.e-1e-3);
const fitA=(t0,t1,nm)=>{let b=blk(t0);if(b&&b.k==='A'){const e=Math.min(t1,b.e-.05);if(e-t0<.9){DROP.push('DROP curto '+nm+' @'+t0.toFixed(1));return null}return [t0,e]}
  const nx=BLK.find(x=>x.k==='A'&&x.s>=t0);if(nx&&nx.s-t0<=D.MAXSHIFT){DROP.push('shift '+(nx.s-t0).toFixed(1)+'s '+nm+' @'+t0.toFixed(1));{const e=Math.min(t1,nx.e-.05);if(e-(nx.s+.1)<.9){DROP.push('DROP curto '+nm+' @'+t0.toFixed(1));return null}return [nx.s+.1,e]}}
  DROP.push('DROP '+nm+' @'+t0.toFixed(1));return null};
const stubD=()=>document.createElement('div');
const tl=gsap.timeline({paused:true});const EV=[];const ev=(t,n)=>EV.push([+(+t).toFixed(3),n]);
const $=s=>document.querySelector(s);const A=k=>typeof k==='number'?k:T[k];
const mk=(cls,html,parent,css)=>{const d=document.createElement('div');if(cls)d.className=cls;if(html!=null)d.innerHTML=html;for(const [k,v] of Object.entries(css||{})){d.style[k]=(typeof v==='number'&&!/opacity|zIndex|lineHeight|fontWeight/.test(k))?v+'px':v}(parent||$('#hud')).appendChild(d);return d};
const L=n=>`assets/logos/${n}.png`;
const im=(n,w,extra='')=>`<img src="${L(n)}" style="width:${w}px;max-height:${w}px;object-fit:contain;${extra}">`;
const TX=(t,s,col)=>`<span style="font:400 ${s||80}px Anton;color:${col||'#fff'}">${t}</span>`;
/* ---------- avatar sempre ---------- */
/* ---------- legendas palavra a palavra ---------- */
const KEY=/^(liber|nt|windows|linux|reactos|fork|wine|ia|sala|limpa|hoje|64|24h2|11|wsl|112|132|28%|20|alpha|experimental|vibe|kernel|winget|ubuntu|gpl3|vm|nunca|distro|mint|zorin|ntfs)/i;
if(CAPS)(function caps(){const W=D.WORDS;let ch=[],cur=[];
 W.forEach((w,i)=>{cur.push(w);const last=i===W.length-1||(W[i+1].s-w.e>.5);if(/[.,?!]$/.test(w.w)||cur.length>=6||last){ch.push(cur);cur=[]}});
 ch.forEach((c,ci)=>{const box=mk('ant','',null,{position:'absolute',left:130,right:150,bottom:40,textAlign:'center',fontSize:'42px',lineHeight:'1.1',color:'#fff',textShadow:'0 4px 18px #000,0 0 6px #000',whiteSpace:'nowrap',zIndex:9});
  c.forEach(w=>{const sp=document.createElement('span');sp.textContent=w.w.replace(/[.,?!]$/,'')+' ';sp.style.opacity=0;if(KEY.test(w.w.replace(/[^\wÀ-ú%]/g,'')))sp.style.color=AMB;box.appendChild(sp);tl.set(sp,{opacity:1},w.s)});
  gsap.set(box,{opacity:0});const nx=ch[ci+1]?ch[ci+1][0].s-.06:1e9;
  tl.set(box,{opacity:1},c[0].s-.05).set(box,{opacity:0},Math.min(c[c.length-1].e+.28,nx))});
})();
/* ---------- blocos F (vídeo no CapCut): só o selo (pill) é desenhado aqui ---------- */
BLK.filter(b=>b.k==='F'&&b.pill).forEach(b=>pill(b.s+.5,b.e-.4,b.pill,undefined,true));
/* ---------- componentes ---------- */
function pill(t0,t1,txt,x,force){const bb=blk(t0);if(!force&&!(bb&&(bb.k==='F'||bb.k==='A')))return stubD();if(bb)t1=Math.min(t1,bb.e-.05);const p=mk('',txt,null,{position:'absolute',left:x||34,bottom:118,background:'rgba(8,14,26,.94)',border:'1px solid rgba(255,255,255,.28)',borderLeft:'6px solid '+AMB,borderRadius:12,padding:'10px 22px',font:'800 32px Inter,sans-serif',color:'#fff',zIndex:8});gsap.set(p,{opacity:0});
  tl.fromTo(p,{opacity:0,x:-80},{opacity:1,x:0,duration:.5,ease:E,immediateRender:false},t0);ev(t0,'pop');tl.to(p,{opacity:0,x:-60,duration:.35,immediateRender:false},t1-.35);return p}
function bub(cx,cy,icon,label,t0,t1,col,o){o=o||{};const f=fitA(t0,t1,'bub '+label);if(!f)return stubD();[t0,t1]=f;if(o.strike&&A(o.strike)>t1)o=Object.assign({},o,{strike:null});const S=o.s||170;const d=mk('',`<div style="position:relative;width:${S}px;height:${S}px;border-radius:50%;border:4px solid ${col||'#fff'};background:rgba(10,18,32,.93);display:flex;align-items:center;justify-content:center;color:#fff;box-shadow:0 0 30px rgba(0,0,0,.5);margin:0 auto;overflow:hidden">${icon}</div><div style="margin-top:14px;font:800 ${o.fs||30}px Inter,sans-serif;color:#fff;text-align:center;line-height:1.1;text-shadow:0 3px 12px #000">${label||''}</div>`,null,{position:'absolute',left:cx-170,top:cy-S/2,width:340,zIndex:5});
  gsap.set(d,{opacity:0,scale:.6});tl.to(d,{opacity:1,scale:1,duration:.5,ease:'back.out(1.7)',immediateRender:false},t0);ev(t0,'pop');
  if(o.strike&&A(o.strike)>=t0){const x=mk('',`<svg width="${S+40}" height="${S+40}" viewBox="0 0 100 100"><path d="M18 18 82 82M82 18 18 82" stroke="#ff3b3b" stroke-width="9" stroke-linecap="round"/></svg>`,d,{position:'absolute',left:170-(S+40)/2,top:-20,zIndex:3});gsap.set(x,{opacity:0});d.firstChild.style.overflow='visible';
    tl.fromTo(x,{opacity:0,scale:1.6},{opacity:1,scale:1,duration:.25,ease:'power4.out',immediateRender:false},A(o.strike));ev(A(o.strike),'hit')}
  tl.to(d,{opacity:0,scale:.92,duration:.35,immediateRender:false},t1);return d}
function arr(x1,x2,y,t0,t1,col){const f=fitA(t0,t1,'arr');if(!f)return;[t0,t1]=f;col=col||'#fff';const l=mk('',null,null,{position:'absolute',left:x1,top:y-3,width:0,height:6,background:col,borderRadius:3,zIndex:5});const h=mk('',null,null,{position:'absolute',left:x2-22,top:y-14,width:0,height:0,borderTop:'14px solid transparent',borderBottom:'14px solid transparent',borderLeft:'22px solid '+col,zIndex:5});gsap.set(h,{opacity:0});
  tl.to(l,{width:x2-x1-18,duration:.6,ease:'power2.inOut',immediateRender:false},t0);tl.to(h,{opacity:1,duration:.1,immediateRender:false},t0+.55);tl.to([l,h],{opacity:0,duration:.35,immediateRender:false},t1)}
function stamp(txt,t0,t1,x,y,col,rot,fs,big){const f=fitA(t0,t1,'stamp '+txt);if(!f)return stubD();[t0,t1]=f;col=col||AMB;const s=mk('ant',txt,null,{position:'absolute',left:x,top:y,fontSize:(fs||46)+'px',color:col,border:'4px solid '+col,padding:'0 22px',borderRadius:8,transform:`rotate(${rot===undefined?-3:rot}deg)`,background:'rgba(5,11,22,.85)',whiteSpace:'nowrap',zIndex:7});
  gsap.set(s,{opacity:0,scale:1.6});tl.to(s,{opacity:1,scale:1,duration:.25,ease:'power4.out',immediateRender:false},t0);ev(t0,'hit');if(big)ev(t0-.05,'whoosh');tl.to(s,{opacity:0,duration:.3,immediateRender:false},t1);return s}
function card(t0,t1,title,items,x,y,w){const f=fitA(t0,t1,'card '+title);if(!f)return stubD();[t0,t1]=f;items=items.filter(([a,tt])=>{const ok=A(tt)<t1-.5;if(!ok)DROP.push('DROP linha '+a);return ok});const c=mk('',`<div style="font:800 28px Inter,sans-serif;color:#fff;margin-bottom:12px">${title}</div>`,null,{position:'absolute',left:x,top:y,width:w||470,padding:'18px 22px',background:'rgba(10,16,30,.95)',border:'1px solid rgba(255,255,255,.22)',borderRadius:16,zIndex:7});
  gsap.set(c,{opacity:0});tl.fromTo(c,{opacity:0,x:60},{opacity:1,x:0,duration:.5,ease:E,immediateRender:false},t0);ev(t0,'pop');tl.to(c,{opacity:0,duration:.35,immediateRender:false},t1);
  items.forEach(([tx,tt],i)=>{const r=mk('',`<span style="display:inline-block;width:34px;height:34px;border-radius:50%;background:${AMB};color:#111;text-align:center;line-height:34px;font:800 20px Inter,sans-serif;margin-right:12px">${i+1}</span>${tx}`,c,{font:'700 25px Inter,sans-serif',color:'#fff',padding:'9px 0'});gsap.set(r,{opacity:0});tl.to(r,{opacity:1,duration:.3,immediateRender:false},A(tt));ev(A(tt),'tick')});return c}
function txt(t0,t1,html,x,y,css){const f=fitA(t0,t1,'txt '+html.replace(/<[^>]+>/g,'').slice(0,30));if(!f)return stubD();[t0,t1]=f;const d=mk('',html,null,Object.assign({position:'absolute',left:x,top:y,font:'800 34px Inter,sans-serif',color:'#fff',textShadow:'0 3px 12px #000',zIndex:6,whiteSpace:'nowrap'},css||{}));gsap.set(d,{opacity:0});
  tl.fromTo(d,{opacity:0,y:16},{opacity:1,y:0,duration:.4,ease:E,immediateRender:false},t0);tl.to(d,{opacity:0,duration:.3,immediateRender:false},t1);return d}
function typeIn(el,s,t0,dur){const o={n:0};tl.to(o,{n:s.length,duration:dur,ease:'none',immediateRender:false,onUpdate:()=>{el.textContent=s.slice(0,Math.round(o.n))}},t0)}
function bar(t0,t1,x,y,w,label,val,fill,col,pct){const f=fitA(t0,t1,'bar');if(!f)return;[t0,t1]=f;const b=mk('',`<div style="font:800 26px Inter,sans-serif;margin-bottom:8px">${label}</div><div style="width:${w}px;height:44px;border:3px solid rgba(255,255,255,.5);border-radius:10px;background:rgba(10,16,30,.9);position:relative;overflow:hidden"><i style="display:block;height:100%;width:0;background:${col}"></i><span class="ant" style="position:absolute;right:14px;top:3px;font-size:32px">${val}</span></div>`,null,{position:'absolute',left:x,top:y,zIndex:6});gsap.set(b,{opacity:0});
  tl.to(b,{opacity:1,duration:.3,immediateRender:false},t0);tl.to(b.querySelector('i'),{width:(pct*100)+'%',duration:1.2,ease:'power2.out',immediateRender:false},t0+.2);tl.to(b,{opacity:0,duration:.3,immediateRender:false},t1)}
/* ---------- página com marca-texto (estilo G1: uma cor só, anima da esquerda p/ direita) ---------- */
function page(b){const P=D.PAGES[b.page];const k=1280/1920;const w=mk('',null,null,{position:'absolute',inset:0,zIndex:6,overflow:'hidden',background:'#fff'});gsap.set(w,{opacity:0});
  const cam=mk('',null,w,{position:'absolute',inset:0,transformOrigin:'0 0'});const im_=document.createElement('img');im_.src='pages/'+b.page+'.png';im_.style.cssText='width:1280px;height:720px;display:block';cam.appendChild(im_);
  const r0=P.marks[b.marks[0].i]&&P.marks[b.marks[0].i].rects[0];const fx=r0?(r0[0]+r0[2]/2)*k:640,fy=r0?(r0[1]+r0[3]/2)*k:360;const z=1.14;
  const tx=Math.max(-(z-1)*1280,Math.min(0,640-fx*z)),ty=Math.max(-(z-1)*720,Math.min(0,360-fy*z));
  tl.fromTo(cam,{scale:1,x:0,y:0},{scale:z,x:tx,y:ty,duration:b.e-b.s,ease:'power1.inOut',immediateRender:false},b.s);
  tl.fromTo(w,{opacity:0},{opacity:1,duration:.18,immediateRender:false},b.s);tl.to(w,{opacity:0,duration:.15,immediateRender:false},b.e-.15);ev(b.s,'whoosh');
  b.marks.forEach(m=>{const mk_=P.marks[m.i];if(!mk_)return;mk_.rects.forEach(([x,y,ww,hh],j)=>{const d=mk('',null,cam,{position:'absolute',left:x*k-4,top:y*k-2,width:0,height:hh*k+4,background:'rgba(255,196,0,.58)',mixBlendMode:'multiply',borderRadius:3});
    tl.to(d,{width:ww*k+8,duration:.55,ease:'power2.inOut',immediateRender:false},m.t+j*.5)});ev(m.t,'tick')})}
BLK.filter(b=>b.k==='P').forEach(page);
/* ---------- avatar (kit) ---------- */
(function(){const dur=10;gsap.set('#av',{opacity:1});tl.to('#av .ring',{rotation:360,duration:dur,ease:'none'},0);tl.to('#av',{y:-5,duration:1.25,ease:'sine.inOut',yoyo:true,repeat:7},0)})();
/* ---------- CENAS ---------- */
const X=[300,640,980];
/* 0: gancho */
bub(400,290,im('windows',110),'Windows 11',.3,T.a_linux-.2,'#4aa3ff');arr(500,700,290,1.0,T.a_linux-.2);
[['Sem licença',T.a_lic],['Sem conta Microsoft',T.a_conta],['Código aberto',T.a_open]].forEach(([s,t],i)=>{const c=mk('',s,null,{position:'absolute',left:720,top:200+i*80,font:'800 34px Inter,sans-serif',padding:'10px 22px',background:'rgba(10,16,30,.93)',borderLeft:'6px solid '+AMB,borderRadius:8,zIndex:5});gsap.set(c,{opacity:0});(()=>{const f=fitA(t,T.a_linux-.2,'hook '+s);if(!f)return;tl.fromTo(c,{opacity:0,x:60},{opacity:1,x:0,duration:.45,ease:E,immediateRender:false},f[0]);ev(f[0],'pop');tl.to(c,{opacity:0,duration:.3,immediateRender:false},f[1])})()});
/* 25.9: não é Linux */
bub(400,290,im('libernt-avatar',150),'LiberNT',T.a_notlinux,T.a_hoje-.3,BLU);
bub(880,290,im('tux',130),'Linux',T.a_notlinux+.6,T.a_hoje-.3,'#fff',{strike:T.a_kernel});
stamp('NÃO É DISTRO LINUX',T.a_notlinux+1.2,T.a_kernel-.4,330,500,AMB,-2,44,true);
txt(T.a_kernel+.4,T.a_hoje-.3,'Sem kernel Linux. O kernel é o <span style="color:'+AMB+'">NT</span>',330,500);
/* 55.8: nome */
bub(440,290,TX('LIBER',66),'livre',T.a_liber,T.a_90-.3,'#fff');
(function(){const f=fitA(T.a_nt,T.a_90-.3,'+');if(!f)return;const p=mk('',TX('+',90,AMB),null,{position:'absolute',left:612,top:232,zIndex:5});gsap.set(p,{opacity:0});tl.to(p,{opacity:1,duration:.2,immediateRender:false},f[0]);tl.to(p,{opacity:0,duration:.3,immediateRender:false},f[1])})();
bub(840,290,TX('NT',100,AMB),'o núcleo do Windows',T.a_nt,T.a_90-.3,AMB);
bub(400,290,im('microsoft',120),'Windows NT · anos 90',T.a_w11,T.a_recriar-.3,'#fff');arr(500,700,290,T.a_w11-.2,T.a_recriar-.3);bub(880,290,im('windows',110),'Windows 11 · moderno',T.a_w11,T.a_recriar-.3,'#4aa3ff');
/* 89: distro+wine vs NT */
bub(400,290,im('tux',130),'Distro Linux',T.a_wine,T.a_nt2-.15,'#fff');
bub(880,290,im('wine',120),'Wine',T.a_wine,T.a_nt2-.15,'#fff');arr(500,700,290,T.a_wine+.2,T.a_nt2-.15);
bub(640,300,im('libernt-avatar',180),'Já é um sistema NT',T.a_nt2,T.a_react-.3,BLU,{s:210,fs:38});
/* 135: alpha + 2003 */
stamp('AINDA EM ALPHA',T.a_alpha+.2,T.a_alpha+4.2,420,260,'#ff5252',-3,56,true);
bub(400,290,im('reactos',130),'ReactOS',T.a_2003-3.5,T.a_fork-.3,'#fff');arr(500,700,290,T.a_2003-.6,T.a_fork-.3);bub(880,290,im('microsoft',120),'Windows Server 2003',T.a_2003,T.a_fork-.3,'#fff');
/* 154: fork */
bub(300,270,im('reactos',130),'ReactOS',T.a_fork,T.a_seg-.3,'#fff');arr(400,820,270,T.a_fork+.4,T.a_seg-.3,AMB);
txt(T.a_fork+.7,T.a_seg-.3,'<span class="ant" style="font-size:56px;color:'+AMB+'">FORK</span>',520,190);
bub(980,270,im('libernt-avatar',150),'LiberNT',T.a_fork+1.0,T.a_seg-.3,BLU);
txt(T.a_diff,T.a_seg-.3,'alvo: Windows Server 2003',150,420,{font:'700 28px Inter',color:'#bbb'});
txt(T.a_diff+.5,T.a_seg-.3,'alvo: <span style="color:'+AMB+'">Windows 11 24H2</span>',800,420,{font:'700 30px Inter'});
/* 180: specs */
(function(){const it=[[T.a_seg,im('windows',90),'Windows 11 24H2'],[T.a_64,TX('64',70),'bits'],[T.a_intel,im('intel',100)+'<span style="width:8px"></span>',"Intel e AMD"],[T.a_arm,im('arm',100),'ARM'],[T.a_riscv,im('riscv',100),'RISC-V'],[T.a_rasp,im('raspberry_pi',100),'Raspberry Pi']];
 it.forEach(([t,ic,lb],i)=>{const row=i<3?0:1,col=i%3;bub(260+col*380,230+row*210,ic,lb,t,T.a_nolink-.4,i===0?'#4aa3ff':'#fff',{s:130,fs:26})});
 const amd=mk('',im('amd',70),null,{position:'absolute',left:260+380*2+0,top:0,opacity:0});
 stamp('CÓDIGO ABERTO · GPL3',T.a_gpl,T.a_nolink-.4,380,610,'#6cf08e',-1,40)})();
/* 215: sem ligação + trocado */
card(T.a_boot-.3,T.a_ntfs-.3,"Já foi trocado:",[['Bootloader',T.a_boot],['Parte gráfica',T.a_graf],['Gerenciador de memória',T.a_graf+1.2],['O próprio kernel',T.a_kern2]],760,90,470);
/* 236: ntfs + hardware */
bub(300,290,im('windows',100),'NTFS atualizado',T.a_ntfs,T.a_visual-.3,'#4aa3ff',{s:150,fs:28});
bub(540,290,im('usb',110),'USB 3.0',T.a_hw,T.a_visual-.3,'#fff',{s:150,fs:28});bub(780,290,im('nvme',110),'SSD NVMe',T.a_hw+1.2,T.a_visual-.3,'#fff',{s:150,fs:28});bub(1020,290,im('uefi',110),'PCI Express e Wi‑Fi',T.a_hw+2.4,T.a_visual-.3,'#fff',{s:150,fs:28});
/* 271: terminal Linux */
(function(){const f=fitA(T.a_term,T.a_novm-.2,'terminal');if(!f)return;const t0=f[0],t1=f[1];const tw=mk('mono','',null,{position:'absolute',left:190,top:90,width:900,height:420,borderRadius:20,background:'#0f1210',border:'3px solid rgba(255,255,255,.16)',overflow:'hidden',boxShadow:'0 20px 60px rgba(0,0,0,.6)',zIndex:5});
 mk('',null,tw,{position:'absolute',left:0,top:0,width:900,height:54,background:'#1d201c'});['#f92672','#e6db74','#a6e22e'].forEach((c,i)=>mk('',null,tw,{position:'absolute',left:24+i*30,top:18,width:18,height:18,borderRadius:'50%',background:c}));
 mk('','usuario@LiberNT: ~',tw,{position:'absolute',left:0,right:0,top:12,textAlign:'center',font:'500 22px JBM,monospace',color:'#8f908a'});
 const c1=mk('',null,tw,{position:'absolute',left:36,top:80,font:'700 28px JBM,monospace',color:'#a6e22e',whiteSpace:'pre'});typeIn(c1,'$ ubuntu',t0+.5,.8);
 const rows=[['Ubuntu 26.04 LTS',T.a_ubuntu,'#f8f8f2'],['Baixando pacotes dos servidores da Canonical...',T.a_ubuntu+1.8,'#66d9ef'],['$ gnome-text-editor &',T.a_gnome-.6,'#a6e22e'],['[janela GNOME aberta na área de trabalho]',T.a_gnome+1.4,'#e6db74']];
 rows.forEach(([s,t,c],i)=>{const g=mk('',s,tw,{position:'absolute',left:36,top:140+i*62,font:'700 26px JBM,monospace',color:c,whiteSpace:'pre'});gsap.set(g,{opacity:0});tl.to(g,{opacity:1,duration:.15,immediateRender:false},t);ev(t,'tick')});
 gsap.set(tw,{opacity:0});tl.fromTo(tw,{opacity:0,scale:.95},{opacity:1,scale:1,duration:.35,ease:E,immediateRender:false},t0);tl.to(tw,{opacity:0,duration:.3,immediateRender:false},t1);
 bub(150,610,im('ubuntu',90),'',T.a_ubuntu,t1,'#fff',{s:110});bub(1130,610,im('gnome',90),'',T.a_gnome,t1,'#fff',{s:110})})();
/* 288: sem VM */
bub(400,290,im('tux',130),'Kernel Linux',T.a_novm,T.a_wsl-.3,'#fff',{strike:T.a_novm+1.4});bub(880,290,TX('VM',90),'Máquina virtual',T.a_novm+.5,T.a_wsl-.3,'#fff',{strike:T.a_novm+2.0});
txt(T.a_novm+3,T.a_wsl-.3,'O próprio projeto <span style="color:'+AMB+'">roda os programas</span>',330,500);
/* 296: WSL */
bub(400,290,im('wsl',120),'WSL · 2016',T.a_wsl,T.a_abandon-.3,'#fff');txt(T.a_2016+.3,T.a_abandon-.3,'Linux sem kernel Linux',330,500);
bub(400,290,im('wsl',120),'WSL 1',T.a_abandon,T.a_exp-.3,'#fff');arr(500,700,290,T.a_abandon+.3,T.a_exp-.3);bub(880,290,im('wsl',120),'WSL 2 · kernel Linux em VM leve',T.a_abandon+1.1,T.a_exp-.3,'#4aa3ff');
stamp('EXPERIMENTAL',T.a_exp,T.a_bench-.3,420,250,AMB,-3,64);txt(T.a_exp+1.2,T.a_bench-.3,'sem aceleração de vídeo e som',360,420,{font:'800 34px Inter'});
/* 322: benchmarks */
bub(400,260,im('libernt-avatar',140),'LiberNT',T.a_bench,T.a_132-.3,BLU,{s:180});bub(880,260,im('windows',110),'Windows 11 (Mac M3 Pro)',T.a_bench+.6,T.a_132-.3,'#4aa3ff',{s:180});

bar(T.a_112,T.a_20-.2,250,300,780,'LiberNT venceu','112 de 132',0,'#4aa3ff',112/132);
txt(T.a_20,T.a_28-.2,'<span class="ant" style="font-size:150px;color:#6cf08e">+20x</span><div style="font:700 28px Inter;text-align:center">em alguns testes</div>',420,170);
txt(T.a_28,T.a_dev-.3,'<span class="ant" style="font-size:150px;color:#ff5252">−28%</span><div style="font:700 28px Inter;text-align:center">no pior resultado</div>',420,170);
stamp('NÚMEROS DOS PRÓPRIOS DEVS',T.a_dev,T.a_cur-.3,260,300,AMB,-2,52);txt(T.a_cur+1.2,T.a_ia-.3,'ninguém de fora confirmou',430,430,{font:'800 36px Inter'});
stamp('CURIOSIDADE, NÃO PROVA',T.a_cur+.2,T.a_ia-.3,300,300,'#ff5252',-2,54);
/* 375: IA */
bub(400,290,im('reactos',130),'ReactOS · 30 anos',T.a_cur+5.5,T.a_ia-.3,'#fff',{s:150,fs:26});
bub(400,290,TX('IA',100,AMB),'ajuda a escrever e revisar',T.a_ia,T.a_rev-.3,AMB);
bub(400,290,TX('✔',100,'#6cf08e'),'Tudo revisado por uma pessoa',T.a_rev,T.a_sala-.3,'#6cf08e');bub(880,290,TX('IA',70,AMB),'Quem usa IA avisa onde',T.a_rev+3.2,T.a_sala-.3,AMB,{s:150});
stamp('SALA LIMPA',T.a_sala,T.a_perm-.3,440,270,AMB,-3,72);txt(T.a_sala+1.6,T.a_perm-.3,'nunca copia código do Windows',350,410,{font:'800 34px Inter'});
card(T.a_perm-.2,T.a_divide-.3,'Fontes permitidas',[['Documentação pública da Microsoft',T.a_perm+.8],['Headers oficiais do SDK do Windows',T.a_perm+4.0],['Ícones e recursos públicos',T.a_perm+8.0]],330,120,620);
/* 431: kernel */
bub(400,290,TX('⚠',100,AMB),'Kernel: parte sensível',T.a_krn,T.a_util-.3,AMB);arr(500,700,290,T.a_krn+3,T.a_util-.3,AMB);bub(880,290,TX('!',110,'#ff5252'),'Erro pequeno vira falha grande',T.a_krn+3.6,T.a_util-.3,'#ff5252');
stamp('REVISÃO HUMANA NÃO É DETALHE',T.a_krn+8,T.a_util-.3,200,500,AMB,-2,44);
/* 456: dá pra usar? */
bub(400,290,TX('?',110),'Dá pra usar?',T.a_util,T.a_hnao,'#fff');stamp('HOJE, NÃO',T.a_hnao,T.a_prel-.3,430,260,'#ff5252',-3,84,true);
card(T.a_prel-.2,T.a_vm-.3,'Versões públicas',[['Pré-lançamentos de teste',T.a_prel+.8],['Recursos de depuração',T.a_prel+3.4],['Programas incompletos e poucos drivers',T.a_prel+5.4]],330,120,650);
bub(400,290,TX('VM',90),'Máquina virtual',T.a_vm,T.a_itc-.3,'#fff');bub(880,290,TX('PC',90),'Computador reserva',T.a_vm+1,T.a_itc-.3,'#fff');stamp('NUNCA NO PC PRINCIPAL',T.a_vm+3,T.a_itc-.3,350,510,'#ff5252',-2,44);
/* 478-496: IT-Connect em cima do footage */
pill(T.a_itc+.4,T.a_out-.2,'IT‑Connect (França): teste em VM');pill(T.a_out,T.a_nov-.2,'Outubro: reiniciava sem parar');pill(T.a_nov,T.a_expl-.2,'Novembro: ligava, Secure Boot desligado');pill(T.a_expl,T.a_wccf-.3,'Explorer, Bloco de notas e Configurações: ok');
pill(T.a_wccf+.4,T.a_jogos-.2,'Wccftech: longe de substituir o Windows 11');pill(T.a_jogos,T.a_vale-.3,'Jogos, Steam e Adobe: ainda não');
/* 512: conclusão */
bub(400,290,im('windows',110),'Trocar o Windows?',T.a_vale,T.a_acomp-.2,'#4aa3ff',{strike:T.a_vale+1.2});stamp('NÃO VALE A PENA',T.a_vale+1.4,T.a_acomp-.2,400,480,'#ff5252',-2,52,true);
stamp('PROJETO PARA ACOMPANHAR',T.a_acomp,T.a_nunca-.3,260,270,AMB,-2,58);txt(T.a_acomp+1.4,T.a_nunca-.3,'não para usar',470,400,{font:'800 44px Inter'});
bub(400,290,im('reactos',130),'30 anos de ReactOS',T.a_nunca,T.a_resp-.3,'#fff');txt(T.a_nunca+3,T.a_resp-.3,'ainda sem sistema utilizável',720,265,{font:'800 34px Inter',color:AMB});
bub(300,290,im('tux',130),'Uma distro Linux',T.a_resp,T.a_outros-.3,'#fff');bub(640,290,im('linux_mint',130),'Linux Mint',T.a_mint,T.a_outros-.3,'#6cf08e');bub(980,290,im('zorin',130),'Zorin OS',T.a_zorin,T.a_outros-.3,'#4aa3ff');
card(T.a_outros,T.a_like-.3,'Outros vídeos no canal',[['Clones do Windows com Linux',T.a_outros+.8],['Clones do macOS com Linux',T.a_outros+4]],330,150,620);
tl.to({},{duration:.001},Math.max(DUR,10));window.DROP=DROP;
/* ---------- seek ---------- */
window.DUR=DUR;window.EV=EV;window.READY=true;
window.__seek=async t=>{tl.time(t,false)};
