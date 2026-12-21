const RED='#ff4a4a',GRN='#6cf08e',WB='#4aa3ff';
const t=(k,o)=>T[k]+(o||0);
const slide=(d,cx,to,at)=>tl.to(d,{x:to-cx,duration:.5,ease:'power2.inOut',immediateRender:false},at);
const offs=(d,off)=>gsap.set(d,{x:off});
const M=(a,off,b)=>Math.min(T[a]+off,T[b]-.3);
function seqRow(items,tt,te,sp,cy,ar){const n=items.length;cy=cy||290;sp=sp||250;te=Math.min(te,tt[n-1]+(n>3?3.3:3.8));
 const px=(i,c)=>640+(i-(c-1)/2)*sp;
 items.forEach(([lg,lb,col,strike],i)=>{const d=bub(px(i,n),cy,lg,lb,tt[i],te,col||'#fff',{s:150,strike:strike});
  offs(d,px(i,i+1)-px(i,n));for(let k=i+1;k<n;k++)slide(d,px(i,n),px(i,k+1),tt[k]-.15)});
 if(ar===1&&n<=3)for(let i=1;i<n;i++)arr(px(i-1,n)+92,px(i,n)-92,cy,tt[n-1]+.35,te,GRN);
 if(ar==='vs'&&n===2){const tv=tt[1]+.35;if(te-tv>.8){const v=mk('ant','VS',null,{position:'absolute',left:600,top:cy-40,width:80,height:80,borderRadius:'50%',background:'rgba(5,11,22,.95)',border:'4px solid #fff',display:'flex',alignItems:'center',justifyContent:'center',fontSize:'38px',color:'#fff',zIndex:6});reg(v,'txt');gsap.set(v,{opacity:0,scale:.5});tl.to(v,{opacity:1,scale:1,duration:.35,ease:'back.out(1.8)',immediateRender:false},tv);tl.to(v,{opacity:0,duration:.3,immediateRender:false},te)}}}
/* chip de texto com ícone (imagem) — sem glifo de seta */
const chip=(icon,txt,col)=>`<span style="display:inline-flex;align-items:center;gap:16px;background:rgba(5,11,22,.92);border:3px solid ${col||'#fff'};border-radius:40px;padding:10px 28px">${icon?`<img src="${L(icon)}" style="width:46px;height:46px">`:''}<span style="font:800 36px Inter,sans-serif;color:#fff">${txt}</span></span>`;
/* cartão de ficha técnica: linhas entram na fala (opaco, sem brilho colorido) */
function spec(t0,t1,logo,title,col,rows,y){t1=Math.min(t1,Math.max(...rows.map(r=>r[1]))+2.4);const f=fitA(t0,t1,'ficha '+title);if(!f)return stubD();[t0,t1]=f;
 const c=mk('',`<div style="display:flex;align-items:center;gap:22px;margin-bottom:14px"><img src="${L(logo)}" style="width:92px;height:92px;border-radius:50%"><span style="font:800 44px Inter,sans-serif;color:#fff">${title}</span></div>`,null,{position:'absolute',left:340,top:y,width:600,padding:'22px 30px',background:'rgba(10,16,30,.95)',border:`3px solid ${col}`,borderRadius:18,zIndex:7});
 reg(c,'card');gsap.set(c,{opacity:0,scale:.9});tl.to(c,{opacity:1,scale:1,duration:.45,ease:'back.out(1.5)',immediateRender:false},t0);ev(t0,'pop');tl.to(c,{opacity:0,duration:.35,immediateRender:false},t1);
 rows.forEach(([tx,tt])=>{if(tt>=t1-.5){DROP.push('DROP linha '+tx);return}const r=mk('',`<span style="width:14px;height:14px;border-radius:50%;background:${col};margin-right:18px;flex:0 0 14px"></span><span>${tx}</span>`,c,{font:'700 36px Inter,sans-serif',color:'#fff',padding:'10px 0',display:'flex',alignItems:'center'});gsap.set(r,{opacity:0});tl.to(r,{opacity:1,duration:.3,immediateRender:false},tt);ev(tt,'tick')});return c}
const MINT=SIDE('linux_mint','MINT 27',GRN),LMD=SIDE('lmde','LMDE 7',WB);
const RN=['Novidades','Hardware','Leveza','Independência','Suporte'];
const rEnd=(a,b)=>Math.min(t(a,3.2),t(b,-.5));
/* ===== ABERTURA ===== */
seqRow([[ph('linux_mint'),'Mint · Ubuntu',GRN],[ph('lmde'),'LMDE · Debian',WB]],[t('a_dois',-.2),t('a_lmde',-.3)],t('a_debian',2.6),420,290,'vs');
ctxt(t('a_pergunta',-.2),t('a_rounds',-.5),chip('e_trophy','Qual vale mais em 2027?',AMB),150);
scoreStrip(RN.map(n=>({name:n,q:true})),t('a_rounds',-.2),42.2,230);
/* ===== POR QUE O LMDE EXISTE ===== */
seqRow([[ph('ubuntu'),'Ubuntu · Canonical','#fff'],[ph('lmde'),'LMDE: plano B',WB]],[t('a_canon',-.3),t('a_planob',-.4)],t('a_planob',4.2),420,290,1);
bub(640,290,im('snap',110),'Mint bloqueou o Snap',t('a_snap',-.4),t('a_snap',5.2),'#fff',{s:170,strike:t('a_snap',1.6)});
seqRow([[ph('lmde'),'Live Installer do LMDE',WB],[ph('linux_mint'),'Agora no Mint 27',GRN]],[t('a_inst',-.3),t('a_live',1.8)],t('a_live',5.5),420,290,1);
cstamp('LMDE DESDE 2010',t('a_2010',-.3),t('a_2010',3.6),300,WB,0,56,false);
cstamp('PEÇA CENTRAL DO MINT',t('a_central',-.3),t('a_central',3.6),300,GRN,0,56,false);
/* ===== FICHAS TÉCNICAS ===== */
spec(t('a_m27',-.3),t('a_gigi',-.6),'linux_mint','Linux Mint 27',GRN,[['Base Ubuntu 26.04 LTS',t('a_u2604',-.3)],['Kernel Linux 7.0',t('a_k7',-.3)],['Cinnamon 6.8 com Wayland',t('a_c68',-.3)],['Suporte até 2031',t('a_2031',-.3)]],150);
spec(t('a_gigi',-.3),t('a_k612',4.2),'lmde','LMDE 7 (Gigi)',WB,[['Base Debian 13',t('a_d13',-.3)],['Kernel 6.12 LTS',t('a_k612',-.3)]],150);
/* ===== ROUND 1 · NOVIDADES (Mint 1 x 0) ===== */
roundCard(1,'Novidades','Wayland, apps novos e PPAs',MINT,LMD,t('a_r1',-.2),rEnd('a_r1','a_wl'));
seqRow([[im('wayland',100),'Mint: Wayland',GRN],[im('e_zzz',95),'Mint: hibernação',GRN]],[t('a_wl',-.3),t('a_hib',-.3)],t('a_novosapps',-.4),360,290);
seqRow([[im('e_calendar',100),'Calendário',GRN],[im('e_keyboard',100),'Terminal',GRN],[im('e_bar-chart',100),'Monitor',GRN],[im('e_file-cabinet',100),'Arquivos compactos',GRN],[im('e_books',100),'Ebooks',GRN]],
 [t('a_cal',-.3),t('a_term',-.3),t('a_mon',-.3),t('a_mon',2.0),t('a_ebook',-.3)],t('a_ppas',-.5),260,290);
seqRow([[ph('ubuntu'),'Mint normal: PPA funciona',GRN],[ph('lmde'),'LMDE: sem PPA',WB,t('a_ppadeb',-.2)]],[t('a_ppas',-.3),t('a_ppadeb',-2.2)],t('a_ppadeb',4.4),420,290,'vs');
seqRow([[im('flatpak',100),'Flatpak',WB],[ph('steam'),'Steam','#fff'],[im('discord',100),'Discord',WB],[ph('obs'),'OBS','#fff']],[t('a_flat',-.3),t('a_steam',-.3),t('a_steam',.5),t('a_steam',1.2)],t('a_menosdor',-.6),360,290);
verdict(1,RN[0],MINT,LMD,1,0,'A',null,t('a_r1p',-.5),Math.min(t('a_r1p',3.4),t('a_r2',-.4)));
/* ===== ROUND 2 · HARDWARE (Mint 2 x 0) ===== */
roundCard(2,'Hardware','Kernel, drivers e placa de vídeo',MINT,LMD,t('a_r2',-.2),rEnd('a_r2','a_kmais'));
seqRow([[im('tux',100),'Mint 27: kernel 7.0',GRN],[im('tux',100),'LMDE: kernel 6.12',WB]],[t('a_kmais',-.3),t('a_k612b',-.4)],t('a_back',-.5),420,290,'vs');
bub(640,290,ph('debian'),'Backports do Debian',t('a_back',-.3),M('a_back',3.6,'a_nv'),WB,{s:170});
bub(640,290,im('nvidia',110),'NVIDIA: Mint tradicional',t('a_nv',-.3),Math.min(t('a_nv',5),t('a_r2p',-.6)),GRN,{s:170});
verdict(2,RN[1],MINT,LMD,2,0,'A',null,t('a_r2p',-.7),Math.min(t('a_r2p',3.2),t('a_r3',-.4)));
/* ===== ROUND 3 · LEVEZA (Mint 2 x 1) ===== */
roundCard(3,'Leveza','Peso do sistema e uso de RAM',MINT,LMD,t('a_r3',-.2),rEnd('a_r3','a_debbaixo'));
seqRow([[ph('debian'),'LMDE: Debian puro',WB],[ph('foto_ram'),'Temporários na RAM',WB]],[t('a_debbaixo',-.3),t('a_ram',-.5)],t('a_r3p',-.5),420,290,1);
verdict(3,RN[2],MINT,LMD,2,1,'B',null,t('a_r3p',-.5),Math.min(t('a_r3p',3.4),t('a_r4',-.4)));
/* ===== ROUND 4 · INDEPENDÊNCIA (2 x 2) ===== */
roundCard(4,'Independência','Quem decide o rumo do sistema',MINT,LMD,t('a_r4',-.2),rEnd('a_r4','a_snaps'));
seqRow([[im('snap',100),'Mint: decisões do Ubuntu','#fff'],[ph('debian'),'LMDE: projeto comunitário',WB]],[t('a_snaps',-.5),t('a_comun',-.4)],t('a_r4p',-.5),420,290,'vs');
verdict(4,RN[3],MINT,LMD,2,2,'B',null,t('a_r4p',-.5),Math.min(t('a_r4p',3.4),t('a_r5',-.4)));
/* ===== ROUND 5 · SUPORTE E FACILIDADE (3 x 2) ===== */
roundCard(5,'Suporte e facilidade','Prazo de suporte e tutoriais',MINT,LMD,t('a_r5',-.2),rEnd('a_r5','a_facil'));
seqRow([[ph('linux_mint'),'Mint: suporte até 2031',GRN],[im('e_books',100),'Mint: mais tutoriais',GRN]],[t('a_sup2031',.3),t('a_tut',-.3)],t('a_r5p',-.5),420,290);
verdict(5,RN[4],MINT,LMD,3,2,'A',null,t('a_r5p',-.5),Math.min(t('a_r5p',3.4),t('a_placar',-.3)));
/* ===== PLACAR FINAL ===== */
{const dt=(t('a_3x2',0)-t('a_placar',0))/6;scoreStrip([{name:RN[0],win:MINT,t:t('a_placar',dt*.5)},{name:RN[1],win:MINT,t:t('a_placar',dt*1.5)},{name:RN[2],win:LMD,t:t('a_placar',dt*2.5)},{name:RN[3],win:LMD,t:t('a_placar',dt*3.5)},{name:RN[4],win:MINT,t:t('a_placar',dt*4.5)}],t('a_placar',-.2),t('a_windows',-.6),210)}
cstamp('3 x 2 PARA O MINT 27',t('a_3x2',-.5),t('a_windows',-.6),470,GRN,0,60,true);
/* ===== VEREDITO POR PERFIL ===== */
seqRow([[ph('windows10_simbolo'),'Vindo do Windows',WB],[ph('linux_mint'),'Mint 27 (tradicional)',GRN]],[t('a_windows',-.3),t('a_windows',3.4)],t('a_exp',-.5),420,290,1);
seqRow([[ph('debian'),'Já usa Debian',WB],[ph('lmde'),'LMDE: mais raiz',WB]],[t('a_exp',-.3),t('a_raiz',-1.5)],t('a_like',-.5),420,290,1);

tl.to({},{duration:.001},Math.max(DUR,10));window.DROP=DROP;window.DUR=DUR;window.EV=EV;window.READY=true;window.__seek=async t=>{tl.time(t,false)};
