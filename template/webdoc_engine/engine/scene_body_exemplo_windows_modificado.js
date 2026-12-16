/* ---------- CENAS (Windows Modificado) ---------- */
const imj=(n,w,extra='')=>`<img src="assets/logos/${n}.jpg" style="width:${w}px;max-height:${w}px;object-fit:contain;border-radius:50%;${extra}">`;
const RED='#ff4a4a',GRN='#6cf08e',WB='#4aa3ff';
const t=(k,o)=>T[k]+(o||0);
const slide=(d,cx,to,at)=>tl.to(d,{x:to-cx,duration:.5,ease:'power2.inOut',immediateRender:false},at);
const offs=(d,off)=>gsap.set(d,{x:off});
const M=(a,off,b)=>Math.min(T[a]+off,T[b]-.3);            /* fim = anchor+off, nunca passa do próximo */
/* linha de bolhas que entram uma a uma e o grupo se recentra a cada entrada */
function seqRow(items,tt,te,sp,cy){const n=items.length;cy=cy||290;sp=sp||250;
 const px=(i,c)=>640+(i-(c-1)/2)*sp;
 items.forEach(([lg,lb,col,strike],i)=>{const d=bub(px(i,n),cy,lg,lb,tt[i],te,col||'#fff',{s:150,strike:strike});
  offs(d,px(i,i+1)-px(i,n));for(let k=i+1;k<n;k++)slide(d,px(i,n),px(i,k+1),tt[k]-.15)})}
const TXT=(s,sz,c)=>TX(s,sz,c);
/* hash: mostra o mecanismo (ISO -> SHA-256 -> impressão digital; depois compara com o hash do site oficial) */
function hashScene(){const HX='9f3b7c1e4a02d8b6e5c9a17f30d4b28e6a1c9f05b7d3e2a48c6f19b0e2d7a35c';const H1=HX.slice(0,32),H2=HX.slice(32);
 const t0=t('a_hash',-.3),tA=t('a_orig',-.7),tB=t('a_orig',-.4),tE=t('a_clonar',-.7);
 /* fase A */
 bub(400,250,im('e_optical-disk',105),'ISO baixada',t0,tA,'#fff',{s:170});arr(503,777,250,t0+.5,tA);
 const fa=fitA(t0+.7,tA,'hash caixa');if(fa){const bx=mk('',`<div class="ant" style="font-size:54px;color:${GRN};border:4px solid ${GRN};border-radius:14px;background:rgba(5,11,22,.92);width:200px;height:96px;display:flex;align-items:center;justify-content:center">SHA-256</div>`,null,{position:'absolute',left:780,top:202,zIndex:6});reg(bx.firstChild,'card');gsap.set(bx,{opacity:0,scale:.7});tl.to(bx,{opacity:1,scale:1,duration:.35,ease:'back.out(1.6)',immediateRender:false},fa[0]);ev(fa[0],'pop');tl.to(bx,{opacity:0,duration:.3,immediateRender:false},fa[1])}
 const fh=fitA(t0+1.4,tA,'hash hex');if(fh){const w0=mk('',null,null,{position:'absolute',left:0,top:392,width:1280,display:'flex',flexDirection:'column',alignItems:'center',zIndex:6});const w=mk('',null,w0,{display:'flex',flexDirection:'column',alignItems:'center',background:'#08111f',border:'3px solid '+GRN,borderRadius:'14px',padding:'10px 26px'});
  const l1=mk('','',w,{font:'700 40px "DejaVu Sans Mono",monospace',color:GRN,letterSpacing:'2px',height:'52px'});const l2=mk('','',w,{font:'700 40px "DejaVu Sans Mono",monospace',color:GRN,letterSpacing:'2px',height:'52px'});
  const cap=mk('','impressão digital do arquivo',w0,{font:'800 30px Inter,sans-serif',color:'#fff',marginTop:'14px',textShadow:'0 3px 12px #000'});reg(cap,'txt');
  gsap.set(w0,{opacity:0});gsap.set(cap,{opacity:0});tl.to(w0,{opacity:1,duration:.2,immediateRender:false},fh[0]);typeIn(l1,H1,fh[0],.9);typeIn(l2,H2,fh[0]+.9,.9);for(let k=0;k<4;k++)ev(fh[0]+k*.45,'tick');
  tl.to(cap,{opacity:1,duration:.3,immediateRender:false},fh[0]+1.9);tl.to(w0,{opacity:0,duration:.3,immediateRender:false},fh[1])}
 /* fase B: comparação com o hash do site oficial */
 const fb=fitA(tB,tE,'hash compara');if(!fb)return;const row=(lbl,logo,y,tt)=>{const r=mk('',`<div style="display:flex;align-items:center;gap:14px;margin-bottom:8px"><img src="${L(logo)}" style="width:40px;height:40px;object-fit:contain"><span style="font:800 30px Inter,sans-serif;color:#fff;text-shadow:0 3px 12px #000">${lbl}</span></div><div class="hx" style="font:700 30px 'DejaVu Sans Mono',monospace;color:#fff;letter-spacing:1px">${HX}</div>`,null,{position:'absolute',left:0,top:y,width:1280,display:'flex',flexDirection:'column',alignItems:'center',zIndex:6});reg(r.lastChild,'txt');gsap.set(r,{opacity:0});tl.fromTo(r,{opacity:0,y:14},{opacity:1,y:0,duration:.35,ease:E,immediateRender:false},tt);ev(tt,'pop');tl.to(r,{opacity:0,duration:.3,immediateRender:false},fb[1]);return r};
 const r1=row('Hash da sua ISO','e_optical-disk',150,fb[0]),r2=row('Hash do site da Microsoft','microsoft',290,fb[0]+.6);
 const tc=fb[0]+1.4;tl.to([r1.lastChild,r2.lastChild],{color:GRN,duration:.4,immediateRender:false},tc);ev(tc,'tick');
 const ck=mk('',`<img src="${L('e_check-mark-button')}" style="width:78px;height:78px">`,null,{position:'absolute',left:0,top:438,width:1280,display:'flex',justifyContent:'center',zIndex:6});reg(ck.firstChild,'txt');gsap.set(ck,{opacity:0,scale:.6});tl.to(ck,{opacity:1,scale:1,duration:.35,ease:'back.out(1.8)',immediateRender:false},tc+.2);tl.to(ck,{opacity:0,duration:.3,immediateRender:false},fb[1]);
 cstamp('IGUAL = ORIGINAL',tc+.6,fb[1],540,GRN,0,56)}
/* 1 gancho */
seqRow([[im('e_feather',92),'Super leve',GRN],[im('e_broom',92),'Sem bloatware',GRN],[im('e_video-game',92),'Mais FPS',GRN]],[t('a_leve',-.2),t('a_lixo',-.2),t('a_fps',-.2)],M('a_fps',3.0,'a_views'),290);
ctxt(t('a_views',-.3),M('a_views',3.6,'a_apelo'),'<span class="ant" style="font-size:100px;color:'+AMB+'">+500 MIL VISUALIZAÇÕES</span>',250,{whiteSpace:'normal'});
cstamp('CHEIO DE APPS QUE VOCÊ NÃO PEDIU',t('a_apps',-.3),M('a_apps',3.8,'a_baixa'),300,AMB,0,48);
cstamp('ISSO É SEGURO?',t('a_seguro',-.2),M('a_seguro',2.6,'a_hoje'),300,AMB,0,76,true);
/* 2 agenda */
seqRow([[im('e_magnifying-glass-tilted-left',90),'1. O que são',AMB],[im('e_scissors',90),'2. O que tiram',AMB],[im('e_newspaper',90),'3. Caso real',AMB],[im('e_balance-scale',92),'4. Veredito',AMB]],[t('a_hoje',-.1),t('a_tiram',-.2),t('a_caso',-.2),t('a_vered',-.2)],t('a_vered',3.2),290);
/* 3 por que explodem */
cstamp('COMPUTADOR É CARO AQUI',t('a_caro',-.2),t('a_caro',3.4),300,AMB,0,56);
bub(400,290,ph('foto_hd'),'HD mecânico',t('a_ram',-1.6),t('a_tpm',-.9),'#fff',{s:170});
bub(880,290,ph('foto_ram'),'2 a 4 GB de RAM',t('a_ram',-1.6),t('a_tpm',-.9),'#fff',{s:170});
bub(400,290,im('windows',110),'Windows 11',t('a_tpm',-.5),t('a_tpm',3.5),WB,{s:170});
bub(880,290,im('e_locked-with-key',105),'Exige TPM 2.0',t('a_tpm',-.5),t('a_tpm',3.5),'#fff',{s:170});
bub(640,290,im('windows10_simbolo',112),'Windows 10',t('a_w10',-.3),M('a_w10',3.2,'a_duas'),WB,{s:180});
cstamp('SEM SUPORTE GRATUITO',t('a_w10',.3),M('a_w10',3.2,'a_duas'),490,RED,0,50);
bub(400,290,im('e_desktop-computer',105),'Comprar PC novo',t('a_duas',-.2),t('a_cont',3.2),'#fff',{s:170,strike:t('a_novo',.8)});
bub(880,290,im('windows10_simbolo',105),'Continuar assim',t('a_duas',-.2),t('a_cont',3.2),'#fff',{s:170,strike:t('a_cont',.9)});
/* 4 o que é */
bub(640,290,im('windows',120),'Windows modificado',t('a_def',-.2),M('a_def',5.2,'a_mexeu'),WB,{s:190});
bub(400,290,im('microsoft',110),'Microsoft',t('a_naoms',-.1),M('a_quem',1.8,'a_ghost'),WB,{s:170,strike:t('a_naoms',1.0)});
bub(880,290,im('e_detective',108),'Quem mexeu?',t('a_naoms',-.1),M('a_quem',1.8,'a_ghost'),AMB,{s:170});
cstamp('VÁRIAS VERSÕES NO BRASIL',t('a_br',-.2),M('a_br',2.8,'a_outro'),300,AMB,0,56);
bub(400,290,im('windows',110),'Windows instalado',t('a_outro',-.2),t('a_oque',-.3),WB,{s:170});
arr(503,777,290,t('a_outro',.4),t('a_oque',-.3));
bub(880,290,im('e_gear',105),'Mudanças depois',t('a_outro',-.2),t('a_oque',-.3),AMB,{s:170});
/* 5 o que tiram: ícones só do que é real; texto onde não há logo oficial */
seqRow([[im('cortana',90),'Cortana',RED],[im('onedrive_cheio',96),'OneDrive',RED,t('a_onedrive',.8)],[im('e_ring-buoy',90),'Recuperação',RED],[im('defender',90),'Defender',RED,t('a_defender',.8)],[im('smartscreen',92),'SmartScreen',RED]],
 [t('a_cortana',-.3),t('a_onedrive',-.3),t('a_rec',-.3),t('a_defender',-.3),t('a_ss',-.3)],t('a_pausar',-.3),260,290);
cstamp('PAUSAR ATUALIZAÇÕES · ATÉ 2077',t('a_pausar',-.2),t('a_pausar',4.2),300,AMB,0,56,true);
cstamp('NÃO É MÁGICA · É TIRAR COISA',t('a_tirar',-.3),M('a_tirar',3.0,'a_ltsc'),300,AMB,0,54);
/* 6 LTSC */
bub(640,290,im('windows',120),'Windows 11 LTSC',t('a_ltsc',-.3),M('a_ltsc',4.6,'a_emp'),WB,{s:190});
cstamp('EDIÇÃO OFICIAL · PARA EMPRESAS',t('a_emp',-.3),t('a_loja',-.3),300,AMB,0,50);
cstamp('LICENCIADO PARA EMPRESAS',t('a_porem',-.2),M('a_porem',4.5,'a_ativador'),300,AMB,0,54);
bub(640,290,im('ativador',182),'Ativador pirata',t('a_ativador',-.4),t('a_ativador',5.0),RED,{s:190});
bub(640,290,im('bitcoin',115),'Roubo de chaves e senhas',t('a_bitcoin',-.3),M('a_bitcoin',3.2,'a_volt'),'#fff',{s:190});
/* 7 como a ISO é mexida */
bub(400,290,im('windows',110),'ISO original',t('a_ferr',-.2),t('a_ferr',7.5),WB,{s:170});
arr(503,777,290,t('a_ferr',.4),t('a_ferr',7.5));
bub(880,290,im('e_hammer-and-wrench',105),'Ferramentas mexem',t('a_ferr',-.2),t('a_ferr',7.5),AMB,{s:170});
cstamp('PROGRAMAS NO PRIMEIRO BOOT',t('a_ponto',-.2),M('a_ponto',3.6,'a_decide'),300,AMB,0,50);
cstamp('QUEM MONTA DECIDE O QUE RODA',t('a_decide',-.2),M('a_decide',3.2,'a_imp'),300,AMB,0,48);
cstamp('IMPOSSÍVEL CONFERIR TUDO',t('a_imp',-.2),M('a_imp',3.4,'a_ativ2'),300,RED,0,54);
/* 8 caso real (prints p_drweb entram como blocos P) */
bub(400,290,ph('drweb'),'Doctor Web · 2023',t('a_junho',-.2),t('a_clipper',-.3),WB,{s:180});
bub(880,290,im('bittorrent',172),'Windows 10 por torrent',t('a_junho',-.2),t('a_clipper',-.3),'#fff',{s:180});
cstamp('CTRL+C · CTRL+V',t('a_ctrl',-.3),M('a_ctrl',2.6,'a_cart'),300,AMB,0,70,true);
bub(400,290,im('bitcoin',110),'Seu endereço',t('a_cart',-.3),M('a_crim',5.0,'a_efi'),'#fff',{s:180,from:640,at:t('a_crim',-.5)});
bub(880,290,im('e_person-supervillain',110),'Endereço do criminoso',t('a_crim',-.3),M('a_crim',5.0,'a_efi'),RED,{s:180});
arr(503,777,290,t('a_crim',.3),M('a_crim',5.0,'a_efi'));
bub(640,290,im('uefi',110),'Partição EFI',t('a_efi',-.3),t('a_anti',3.8),'#fff',{s:180});
cstamp('ANTIVÍRUS NÃO ENXERGA',t('a_anti',-.2),t('a_anti',3.8),490,RED,0,50);
cstamp('NÃO FOI ERRO DO USUÁRIO',t('a_nada',-.2),t('a_nada',3.6),300,AMB,0,52);
/* 9 justiça / riscos */
cstamp('NÃO ESTOU ACUSANDO NINGUÉM',t('a_justo',-.2),t('a_justo',4.6),300,AMB,0,56);
bub(640,290,im('e_joystick',115),'Controle total do PC',t('a_ctrl2',-.4),M('a_ctrl2',6.0,'a_prox'),RED,{s:190});
cstamp('A PRÓXIMA VERSÃO PODE NÃO ESTAR LIMPA',t('a_prox',-.5),M('a_prox',3.2,'a_copia'),300,AMB,0,46);
bub(640,290,im('copia',118),'Cópia alterada por terceiros',t('a_copia',-.3),t('a_copia',3.8),RED,{s:190});
cstamp('SEM DEFENDER · SEM ATUALIZAÇÃO',t('a_defx',-.4),M('a_defx',3.4,'a_lic'),300,RED,0,52,true);
bub(640,290,im('microsoft',120),'Licença: Microsoft',t('a_lic',-.3),t('a_lic',4.5),WB,{s:190});
cstamp('RISCO LEGAL',t('a_legal',-.3),M('a_legal',3.0,'a_naovale'),300,AMB,0,64);
cstamp('NÃO VALE A PENA',t('a_naovale',-.3),M('a_naovale',3.4,'a_ssd'),300,RED,0,70,true);
/* 10 alternativas */
bub(400,290,ph('foto_hd'),'HD mecânico',t('a_ssd',-.5),t('a_ssd',7.0),'#fff',{s:170,strike:t('a_ssd',1.2)});
arr(503,777,290,t('a_ssd',.3),t('a_ssd',7.0));
bub(880,290,ph('foto_ssd'),'SSD',t('a_ssd',-.5),t('a_ssd',7.0),GRN,{s:170});
bub(400,290,ph('foto_ram'),'4 GB',t('a_mem',-.3),M('a_mem',5.0,'a_gt'),'#fff',{s:170});
arr(503,777,290,t('a_mem',.6),M('a_mem',5.0,'a_gt'));
bub(880,290,ph('foto_ram'),'8 GB',t('a_mem',-.3),M('a_mem',5.0,'a_gt'),GRN,{s:170});
seqRow([[im('e_rocket',92),'Programas de inicialização',GRN],[im('e_package',92),'Apps de fábrica',GRN]],[t('a_gt',-.3),t('a_desinst',-.3)],t('a_desinst',4.5),290,330);
cstamp('NADA DISSO É MÁGICA',t('a_nomagica',-.2),M('a_nomagica',2.8,'a_site'),300,AMB,0,60);
/* 11 ISO oficial + hash */
bub(400,290,im('microsoft',110),'Site da Microsoft',t('a_site',-.3),t('a_site',7.0),GRN,{s:180});
bub(880,290,im('links_trio',122),'YouTube, torrent, Drive',t('a_site',-.3),t('a_site',7.0),RED,{s:180,strike:t('a_links',.8)});
hashScene();
cstamp('MESMO COM SITE CLONADO',t('a_clonar',-.3),M('a_clonar',3.0,'a_pagar'),300,AMB,0,52);
/* 12 chave OEM, LTSC */
bub(640,290,im('e_key',112),'Chave OEM',t('a_oem',-.5),t('a_oem',3.5),GRN,{s:190});
cstamp('CHAVE OEM · R$ 50 A R$ 60',t('a_custam',-.2),M('a_custam',3.8,'a_ltsc2'),300,GRN,0,54);
bub(640,290,im('windows',120),'LTSC: edição oficial',t('a_ltsc2',-.3),t('a_ltsc2',5.0),WB,{s:190});
cstamp('VALE TESTAR',t('a_testar',-.3),M('a_testar',3.0,'a_linux'),300,GRN,0,66);
/* 13 Linux */
bub(640,290,im('tux',120),'Linux: grátis',t('a_linux',-.3),M('a_linux',6.0,'a_mint'),'#fff',{s:190});
seqRow([[im('linux_mint',90),'Linux Mint',GRN],[im('zorin',90),'Zorin',GRN]],[t('a_mint',-.3),t('a_zorin',-.3)],M('a_zorin',3.4,'a_cachy'),290);
seqRow([[im('cachyos',160),'CachyOS · games',GRN],[im('puppy',160),'Puppy · PCs antigos',GRN]],[t('a_cachy',-.3),t('a_pup',-.3)],M('a_pup',3.0,'a_like'),340);
tl.to({},{duration:.001},Math.max(DUR,10));window.DROP=DROP;
/* ---------- seek ---------- */
window.DUR=DUR;window.EV=EV;window.READY=true;
window.__seek=async t=>{tl.time(t,false)};
