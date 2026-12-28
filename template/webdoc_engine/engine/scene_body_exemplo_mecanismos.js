/* ===== auxiliares (não mexer) ===== */
const RED='#ff4a4a',GRN=OKC,WB='#4aa3ff';
const t=(k,o)=>T[k]+(o||0);
const slide=(d,cx,to,at)=>tl.to(d,{x:to-cx,duration:.5,ease:'power2.inOut',immediateRender:false},at);
const offs=(d,off)=>gsap.set(d,{x:off});
const M=(a,off,b)=>Math.min(T[a]+off,T[b]-.3);
function seqRow(items,tt,te,sp,cy,ar){const n=items.length;cy=cy||290;sp=sp||250;te=Math.min(te,tt[n-1]+(n>3?3.3:3.8));
 const S=n<=3&&sp>=320?190:150,px=(i,c)=>640+(i-(c-1)/2)*sp;
 items.forEach(([lg,lb,col,strike],i)=>{const d=bub(px(i,n),cy,lg,lb,tt[i],te,col||'#fff',{s:S,strike:strike});
  offs(d,px(i,i+1)-px(i,n));for(let k=i+1;k<n;k++)slide(d,px(i,n),px(i,k+1),tt[k]-.15)});
 if(ar===1&&n<=3)for(let i=1;i<n;i++)arr(px(i-1,n)+S/2+17,px(i,n)-S/2-17,cy,tt[n-1]+.35,te,GRN);
 if(ar==='vs'&&n===2){const tv=tt[1]+.35;if(te-tv>.8){const v=mk('ant','VS',null,{position:'absolute',left:600,top:cy-40,width:80,height:80,borderRadius:'50%',background:'rgba(5,11,22,.95)',border:'4px solid #fff',display:'flex',alignItems:'center',justifyContent:'center',fontSize:'38px',color:'#fff',zIndex:6});reg(v,'txt');gsap.set(v,{opacity:0,scale:.5});tl.to(v,{opacity:1,scale:1,duration:.35,ease:'back.out(1.8)',immediateRender:false},tv);tl.to(v,{opacity:0,duration:.3,immediateRender:false},te)}}}
/* chip de texto com ícone (imagem) — sem glifo de seta */
const chip=(icon,txt,col)=>`<span style="display:inline-flex;align-items:center;gap:16px;background:rgba(5,11,22,.92);border:3px solid ${col||'#fff'};border-radius:40px;padding:10px 28px">${icon?`<img src="${L(icon)}" style="width:46px;height:46px">`:''}<span style="font:800 36px Inter,sans-serif;color:#fff">${txt}</span></span>`;
/* cartão de ficha técnica: linhas entram na fala (opaco, sem brilho colorido) */
function spec(t0,t1,logo,title,col,rows,y){t1=Math.min(t1,Math.max(...rows.map(r=>r[1]))+2.4);const f=fitA(t0,t1,'ficha '+title);if(!f)return stubD();[t0,t1]=f;
 const c=mk('',`<div style="display:flex;align-items:center;gap:22px;margin-bottom:14px"><img src="${L(logo)}" style="width:92px;height:92px;border-radius:50%"><span style="font:800 44px Inter,sans-serif;color:#fff">${title}</span></div>`,null,{position:'absolute',left:340,top:y,width:600,padding:'22px 30px',background:'rgba(10,16,30,.95)',border:`3px solid ${col}`,borderRadius:18,zIndex:7});
 reg(c,'card');gsap.set(c,{opacity:0,scale:.9});tl.to(c,{opacity:1,scale:1,duration:.45,ease:'back.out(1.5)',immediateRender:false},t0);ev(t0,'pop');tl.to(c,{opacity:0,duration:.35,immediateRender:false},t1);
 rows.forEach(([tx,tt])=>{if(tt>=t1-.5){DROP.push('DROP linha '+tx);return}const r=mk('',`<span style="width:14px;height:14px;border-radius:50%;background:${col};margin-right:18px;flex:0 0 14px"></span><span>${tx}</span>`,c,{font:'700 36px Inter,sans-serif',color:'#fff',padding:'10px 0',display:'flex',alignItems:'center'});gsap.set(r,{opacity:0});tl.to(r,{opacity:1,duration:.3,immediateRender:false},tt);ev(tt,'tick')});return c}
const rEnd=(a,b)=>Math.min(t(a,3.2),t(b,-.5));

/* ===== peças próprias deste vídeo ===== */
const KUM='#5cdd8b',ADG='#67b279',VLT='#4aa3ff',NXT='#2f9bff',IMM='#ffb400',WG='#ff6b6b',JEL='#aa5cc3';
const ic=n=>im(n,112);
/* ===== ABERTURA: a conta das assinaturas ===== */
seqRow([[ph('logos/google/drive/icon_color'),'Google Drive','#fff'],[ph('logos/google/photos/icon_color'),'Google Fotos','#fff'],[ic('icons/locked_with_key'),'Senhas','#fff'],[ic('icons/shield'),'VPN','#fff']],[t('a_drive',-.1),t('a_drive',.9),t('a_gerenc',-.1),t('a_gerenc',1.2)],t('a_soma',2.4),250,290);
cstamp('TUDO ASSINATURA',t('a_soma',-.1),t('a_soma',2.4),470,RED,0,56);
seqRow([[ph('logos/linux/icon_yellow'),'Seu servidor, ligado 24 h',GRN],[ic('icons/house'),'Os dados ficam com você',GRN]],[t('a_unico',-.2),t('a_ficam',-.2)],t('a_esse',-.6),420,290,1);
seqRow([[ic('icons/office_building'),'VPS: alugada',WB],[ic('icons/desktop_computer'),'PC velho em casa',WB]],[t('a_vps',-.3),t('a_vps',1.2)],t('a_cinco',-1.2),420,290);
cstamp('5 COISAS NO SEU SERVIDOR',t('a_cinco',-.2),t('a_cinco',3.6),130,AMB,0,64,1);
seqRow([[ic('icons/satellite_antenna'),'Vigia','#fff'],[ic('icons/shield'),'Bloqueio','#fff'],[ic('icons/locked_with_key'),'Senhas','#fff'],[ic('icons/cloud'),'Nuvem','#fff'],[ic('icons/globe'),'VPN','#fff']],[t('a_cinco',.6),t('a_cinco',.9),t('a_cinco',1.2),t('a_cinco',1.5),t('a_cinco',1.8)],t('a_cinco',3.6),225,340);
cstamp('CÓDIGO ABERTO E GRÁTIS',t('a_livre',-.1),t('a_livre',2.6),300,GRN,0,64);
/* ===== POR QUE NÃO SÓ PAGAR? ===== */
seqRow([[ic('icons/money_with_wings'),'Preço sobe',RED],[ic('icons/scissors'),'Plano grátis some',RED],[ic('icons/zzz'),'Serviço acaba',RED]],[t('a_preco',-.1),t('a_preco',1.4),t('a_preco',2.8)],t('a_quem',-.2),340,290);
cstamp('NO SEU SERVIDOR, QUEM DECIDE É VOCÊ',t('a_quem',0),t('a_priv',-.4),300,GRN,0,50);
seqRow([[ic('icons/globe'),'Rede',WB],[ic('icons/ledger'),'DNS',WB],[ic('icons/locked'),'Criptografia',WB],[ph('logos/linux/icon_yellow'),'Linux',WB]],[t('a_rede',-.1),t('a_rede',.6),t('a_rede',1.2),t('a_rede',2)],t('a_rede',5.4),250,290);
/* ===== Nº 5: UPTIME KUMA ===== */
place('Nº 5','logos/uptime_kuma/icon_green','Uptime Kuma: o vigia',t('a_n5',-.1),t('a_kuma',-.3),KUM);
seqRow([[ph('logos/telegram/icon_blue'),'Telegram','#fff'],[im('logos/discord/icon_blue',120),'Discord','#fff'],[ic('icons/envelope'),'E-mail','#fff']],[t('a_tele',-.1),t('a_tele',.9),t('a_tele',1.8)],t('a_como',-.4),340,290);
/* por dentro: pedido e resposta */
{const a=t('a_pedido',-1.2),b=t('a_porta',-.5);bub(270,250,ph('logos/uptime_kuma/icon_green'),'Uptime Kuma',a,b,KUM);bub(1010,250,ic('icons/globe'),'Seu site',a+.3,b,'#fff');wire(365,915,250,a+.5,b);
fly('está no ar?',440,840,200,t('a_pedido',.1),1.3,'#ffffff');fly('200: tudo certo',830,450,200,t('a_200',1.2),1.4,KUM);fly('está no ar?',440,840,200,t('a_500',-.1),1.1,'#ffffff');fly('500: erro',840,440,200,t('a_500',2.6),1.2,RED);
beats(a+.8,b,440,18,t('a_500',3.8),KUM,RED);cstamp('FORA DO AR',t('a_marca',0),b,540,RED,0,44)}
seqRow([[ic('icons/office_building'),'VPS alugada',WB],[ph('photos/hardware/router/three_antennas'),'Roteador de casa',WB]],[t('a_alug',.2),t('a_alug',1.6)],t('a_oper',-.4),420,290,1);
/* ===== PROPAGANDA (corte entre "patrocinador do canal" e "Voltando") ===== */
/* ===== Nº 4: ADGUARD HOME / PI-HOLE ===== */
place('Nº 4','icons/shield','Bloqueio na casa toda',t('a_n4',-.1),t('a_n4',3.4),ADG);
seqRow([[ic('icons/mobile_phone'),'Celular','#fff'],[ic('icons/television'),'TV','#fff'],[ic('icons/joystick'),'Videogame','#fff'],[ic('icons/laptop'),'Visitas','#fff']],[t('a_celtv',-.1),t('a_celtv',.6),t('a_celtv',1.2),t('a_celtv',2.2)],t('a_adg',-.4),250,290);
seqRow([[ph('logos/adguard/home/icon_green'),'AdGuard Home',ADG],[ph('logos/pihole/icon_color'),'Pi-hole',RED]],[t('a_adg',.5),t('a_adg',1.6)],t('a_lista',-.8),420,290);
seqRow([[ic('icons/ledger'),'DNS: a lista telefônica',AMB]],[t('a_lista',-.4)],t('a_lista',3.2),420,290);
/* DNS por dentro */
steps(t('a_nome',-.1),t('a_ip',5.2),300,'O DNS TRADUZ NOME EM NÚMERO',[['youtube.com',t('a_nome',2.2),'#fff'],['DNS',t('a_ip',.6),AMB],['203.0.113.7',t('a_ip',2.2),GRN]]);
{const a=t('a_qual',-.9),m=t('a_seu',-.3),b=t('a_vazio',4.4);bub(270,250,ic('icons/mobile_phone'),'Seu aparelho',a,b,'#fff');bub(1010,250,ic('icons/satellite_antenna'),'DNS da operadora',a+.3,m-.3,'#8a94a6');bub(1010,250,ph('logos/adguard/home/icon_green'),'DNS: seu AdGuard',m,b,ADG);wire(365,915,250,a+.4,b);
fly('qual é o número?',470,810,200,t('a_qual',0),1.4,'#ffffff');fly('203.0.113.7',820,460,200,t('a_dnsop',.8),1.4,'#8a94a6');
swap(t('a_listas',-.1),b,640,430,620,'Lista da comunidade',[[t('a_listas',.2),'anuncios.exemplo',RED],[t('a_listas',1.5),'rastreador.exemplo',RED],[t('a_listas',2.8),'+ centenas de milhares',AMB]],32);
fly('anuncios.exemplo?',480,800,200,t('a_vazio',-1.9),1.3,'#ffffff');fly('0.0.0.0',840,440,200,t('a_vazio',.5),1.5,RED)}
seqRow([[im('logos/google/youtube/icon_red',120),'Anúncio e vídeo: mesmo endereço',RED],[ic('icons/shield'),'Bloqueador no navegador',GRN]],[t('a_yt',-.3),t('a_yt',3.2)],t('a_alem',-.4),420,290);
/* ===== Nº 3: VAULTWARDEN ===== */
place('Nº 3','icons/locked_with_key','Seu gerenciador de senhas',t('a_n3',-.1),t('a_n3',2.8),VLT);
seqRow([[ph('logos/bitwarden/icon_blue_2'),'Bitwarden',VLT],[ph('logos/vaultwarden/icon_black'),'Vaultwarden: seu servidor',VLT]],[t('a_bit',-.1),t('a_vault',-.1)],t('a_rust',-.5),420,290,1);
/* criptografia de ponta a ponta */
{const a=t('a_cofre',-.2),b=t('a_roube',-.3);bub(260,230,ic('icons/mobile_phone'),'Seu aparelho',a,b,GRN);bub(1020,230,ph('logos/linux/icon_yellow'),'Seu servidor',a+.4,b,'#fff');wire(355,925,230,a+.6,b);
fly('cofre cifrado',460,820,180,t('a_cofre',4.2),1.6,AMB);
swap(a+.7,b,260,400,360,'No aparelho',[[a+.8,'banco: Sol#88',GRN],[t('a_mestra',.2),'senha mestra',AMB]],30);
swap(t('a_cofre',5.4),b,1000,400,360,'No servidor',[[t('a_cofre',5.6),'x9$kQ!7vR2…',RED],[t('a_bloco',.8),'a8F3 9c1E 77b0',RED]],30);
cstamp('A SENHA MESTRA NUNCA SAI DAQUI',t('a_mestra',2.4),t('a_bloco',-.3),560,AMB,0,38);cstamp('PONTA A PONTA',t('a_ponta',-.1),b,560,GRN,0,44)}
seqRow([[ic('icons/person_supervillain'),'Roubou o servidor',RED],[ic('icons/locked'),'Arquivo ilegível',GRN]],[t('a_roube',-.1),t('a_roube',2.4)],t('a_https',-.6),420,290,1);
ctxt(t('a_https',.2),t('a_https',3.4),chip('icons/locked','HTTPS obrigatório',GRN),310);
seqRow([[ic('icons/mobile_phone'),'Código em 2 etapas',VLT],[ic('icons/credit_card'),'Cartões',VLT],[ic('icons/memo'),'Notas e documentos',VLT]],[t('a_naoe',1.2),t('a_naoe',3.1),t('a_naoe',3.9)],t('a_fam',-.6),340,290);
seqRow([[ic('icons/house'),'Cofre da família',GRN],[ph('logos/meta/whatsapp/icon_green'),'Senha pelo WhatsApp',RED,t('a_zap',1.6)]],[t('a_fam',-.1),t('a_zap',-.1)],t('a_zap',3.4),420,290);
cstamp('O BACKUP AGORA É COM VOCÊ',t('a_aviso',1.2),t('a_n2',-1.6),300,AMB,0,56);
/* ===== Nº 2: NEXTCLOUD + IMMICH ===== */
place('Nº 2','icons/cloud','A sua própria nuvem',t('a_n2',-.1),t('a_next',-.3),NXT);
seqRow([[ph('logos/google/drive/icon_color'),'Google Drive','#fff'],[im('logos/nextcloud/icon_blue',130),'Nextcloud',NXT]],[t('a_next',1.6),t('a_next',.1)].sort((x,y)=>x-y),t('a_sobe',-.3),420,290,1);
seqRow([[ic('icons/calendar'),'Calendário',NXT],[ic('icons/envelope'),'Contatos',NXT],[ic('icons/memo'),'Editor de documentos',NXT]],[t('a_vaialem',.9),t('a_vaialem',1.7),t('a_vaialem',2.4)],t('a_imm',-1.8),340,290);
seqRow([[ph('logos/google/photos/icon_color'),'Google Fotos','#fff'],[ph('logos/immich/icon_color'),'Immich',IMM]],[t('a_imm',.2),t('a_imm',1.8)],t('a_backup',-.4),420,290,1);
/* busca inteligente: a palavra acende a foto certa */
{const a=t('a_praia',-.5),b=t('a_praia',7.2);swap(a,b,640,90,640,'Buscar nas suas fotos',[[t('a_praia',.4),'praia',AMB],[t('a_praia',1.5),'cachorro',AMB],[t('a_praia',2.4),'bolo de aniversário',AMB]],36);
[['icons/beach','Praia',.4,1.5],['icons/dog','Cachorro',1.5,2.4],['icons/birthday_cake','Aniversário',2.4,7]].forEach(([n,l,p,q],i)=>{const d=bub(320+i*320,390,ic(n),l,a+.3+i*.15,b,'#fff');if(d.firstChild){tl.to(d.firstChild,{borderColor:AMB,scale:1.14,duration:.25,immediateRender:false},t('a_praia',p+.25));tl.to(d.firstChild,{borderColor:'#fff',scale:1,duration:.25,immediateRender:false},t('a_praia',q))}})}
/* foto e palavra viram números parecidos */
{const a=t('a_num',-1.6),b=t('a_agrupa',-1.4);bub(250,180,ic('icons/beach'),'Sua foto',a,b,'#fff',{s:150});swap(t('a_num',-.1),b,760,110,640,'A foto em números',[[t('a_num',0),'0.91  0.12  0.78  0.05',IMM]],36);
bub(250,440,ic('icons/magnifying_glass_tilted_left'),'Você digita: praia',t('a_palavra',-2),b,'#fff',{s:150});swap(t('a_palavra',-.1),b,760,370,640,'A palavra em números',[[t('a_palavra',0),'0.89  0.10  0.80  0.07',IMM]],36);
stamp('PARECIDOS: É ESSA FOTO',t('a_palavra',2.6),b,560,262,GRN,0,40)}
/* ===== Nº 1: WIREGUARD ===== */
place('Nº 1','logos/wireguard/icon_red','WireGuard: a sua própria VPN',t('a_n1',-.1),t('a_wg',-.3),WG);
seqRow([[ph('logos/wireguard/icon_red'),'WireGuard',WG],[ph('logos/linux/icon_yellow'),'No kernel desde o 5.6',WG]],[t('a_wg',1),t('a_56',-1.8)],t('a_codigo',-1.6),420,290,1);
bar(t('a_codigo',-.2),t('a_menos',-.3),290,170,700,'WireGuard','~4 mil linhas',1,GRN,.04);bar(t('a_codigo',1.4),t('a_menos',-.3),290,330,700,'OpenVPN','+100 mil linhas',1,RED,1);
/* par de chaves */
{const a=t('a_publica',-1.8),b=t('a_semuser',1.8);bub(270,250,ic('icons/mobile_phone'),'Seu celular',a,b,'#fff');bub(1010,250,ph('logos/wireguard/icon_red'),'Seu servidor',a+.3,b,WG);wire(365,915,250,a+.5,b);
fly('chave pública',460,820,200,t('a_publica',.4),1.6,GRN);swap(t('a_privada',-.1),b,270,420,380,'Chave privada',[[t('a_privada',0),'nunca sai daqui',AMB]],30);swap(t('a_servg',.2),b,990,420,380,'Chaves aceitas',[[t('a_servg',.4),'celular: ok',GRN]],30)}
{const a=t('a_naoresp',-2.6),b=t('a_dentrot',-.4);bub(270,270,ic('icons/robot'),'Robô procurando alvo',a,b,RED);bub(1010,270,ph('logos/wireguard/icon_red'),'Seu servidor',a+.3,b,WG);wire(365,915,270,a+.5,b);fly('tem alguém aí?',470,810,220,t('a_naoresp',-1.4),1.5,'#ffffff');cstamp('SILÊNCIO',t('a_naoresp',.6),b,470,AMB,0,60)}
seqRow([[ic('icons/house'),'Só o que vai pra sua casa',WB],[ic('icons/globe'),'Ou absolutamente tudo',GRN]],[t('a_decide',1),t('a_decide',3.2)],t('a_wifi',-3.4),420,290);
/* túnel no Wi-Fi público */
{const a=t('a_cripto',-1.2),b=t('a_lembra',-.4);const f=fitA(a,b,'tunel');if(f){const d=mk('',null,null,{position:'absolute',left:300,top:236,width:380,height:68,border:'5px solid '+GRN,borderRadius:36,background:'rgba(10,16,30,.92)',zIndex:4});gsap.set(d,{opacity:0});tl.to(d,{opacity:1,duration:.4,immediateRender:false},a+.4);tl.to(d,{opacity:0,duration:.3,immediateRender:false},f[1])}
bub(210,270,ic('icons/mobile_phone'),'Você no Wi-Fi público',a,b,'#fff');bub(770,270,ph('logos/wireguard/icon_red'),'Seu servidor',a+.3,b,WG);bub(1070,270,ic('icons/globe'),'Internet',a+.6,b,'#fff');arr(870,972,270,a+.9,b,'#fff');
fly('x9$kQ!7v',400,590,270,t('a_cripto',.3),1.6,GRN);bub(490,480,ic('icons/detective'),'Não enxerga nada',t('a_ninguem',-.1),b,RED,{s:150,strike:t('a_ninguem',1.2)})}
seqRow([[ph('logos/wireguard/icon_red'),'Sua VPN',WG],[ph('logos/adguard/home/icon_green'),'Seu AdGuard',ADG],[ic('icons/mobile_phone'),'Celular sem anúncio',GRN]],[t('a_lembra',1.4),t('a_lembra',.2),t('a_lembra',3.6)].sort((x,y)=>x-y),t('a_mais1',-.4),340,290,1);
seqRow([[ic('icons/file_folder'),'Arquivos do PC',WG],[ic('icons/camera'),'Câmera de casa',WG],[ph('logos/linux/icon_yellow'),'Servidor de casa',WG]],[t('a_arq',-.1),t('a_arq',1.3),t('a_arq',2.9)],t('a_honest',-1.2),340,290);
seqRow([[ph('logos/linux/icon_yellow'),'Mesmo endereço, no seu nome',AMB],[ic('icons/detective'),'Não te deixa anônimo',RED]],[t('a_ender',.2),t('a_ender',3)],t('a_prot',-.3),420,290);
/* ===== EM CASA OU VPS? ===== */
/* CGNAT: várias casas atrás de um endereço só */
{const a=t('a_cgnat',-.4),b=t('a_javps',-.3);bub(230,270,ic('icons/house'),'Seu servidor em casa',a,b,GRN);bub(640,270,ic('icons/satellite_antenna'),'CGNAT da operadora',a+.3,b,RED);bub(1050,270,ic('icons/globe'),'Quem está fora',a+.6,b,'#fff');arr(330,540,270,a+.8,b,GRN);wire(735,955,270,a+.8,b,RED);cstamp('DE FORA, NÃO CHEGA',a+1.3,b,470,RED,0,48)}
seqRow([[ic('icons/house'),'Casa: fotos',GRN],[ph('logos/wireguard/icon_red'),'Ligados pela VPN',WG],[ic('icons/office_building'),'VPS: sempre no ar',WB]],[t('a_dois',1.2),t('a_dois',5.2),t('a_dois',2.8)].sort((x,y)=>x-y),t('a_jelly',-3.6),340,290,1);
place('BÔNUS','logos/jellyfin/icon_blue','Jellyfin: o seu streaming',t('a_jelly',-.2),t('a_jelly',3),JEL);
/* ===== QUANTO DE MÁQUINA ===== */
seqRow([[ph('logos/uptime_kuma/icon_green'),'Uptime Kuma',GRN],[ph('logos/adguard/home/icon_green'),'AdGuard',GRN],[ph('logos/vaultwarden/icon_black'),'Vaultwarden',GRN],[ph('logos/wireguard/icon_red'),'WireGuard',GRN]],[t('a_leves',.8),t('a_leves',1.6),t('a_leves',2.2),t('a_leves',2.9)],t('a_pesa',-.4),250,290);
/* números da documentação do Immich (28/12/2026): mínimo 6 GB, recomendado 8 GB */
{const a=t('a_ideia',.1),b=Math.min(t('a_ideia',10),t('a_docker',-3));bar(a,b,290,110,700,'Só os 4 leves','1 a 2 GB',1,GRN,.2);bar(a+1.6,b,290,250,700,'Com o Immich: mínimo','6 GB',1,AMB,.75);bar(a+3.2,b,290,390,700,'Com o Immich: recomendado','8 GB',1,RED,1)}
term(t('a_docker',.6),t('a_vem',-.4),{title:'servidor: um arquivo e um comando',col:'#2496ed',pages:[{lines:[{t:t('a_docker',.9),cmd:'cat compose.yaml'},{t:t('a_docker',1.7),out:'services:'},{t:t('a_docker',1.9),out:'  monitor:'},{t:t('a_docker',2.1),out:'    image: louislam/uptime-kuma:2'},{t:t('a_docker',2.3),out:'    ports: ["3001:3001"]'},{t:t('a_docker',2.5),out:'    volumes: ["./dados:/app/data"]'},{t:t('a_docker',2.7),out:'    restart: unless-stopped'},{t:t('a_docker',3.8),cmd:'docker compose up -d',mk:'docker compose up -d',mt:t('a_docker',5.2)},{t:t('a_docker',6),out:' ✔ Container monitor  Started',c:'ok'}]}]});
/* ===== DOMÍNIO + PROXY REVERSO ===== */
{const b=t('a_proxy',-1.4);swap(t('a_dominio',-.1),b,640,150,560,'Você compra um domínio',[[t('a_dominio',.1),'seudominio.com',AMB]],40);swap(t('a_sub',-.2),b,350,370,500,'Senhas',[[t('a_sub',0),'senhas.seudominio.com',GRN]],32);swap(t('a_sub',1.6),b,930,370,500,'Fotos',[[t('a_sub',1.8),'fotos.seudominio.com',GRN]],32)}
{const a=t('a_proxy',.2),b=t('a_certif',-.8);bub(180,300,ic('icons/mobile_phone'),'Você',a,b,'#fff',{s:150});bub(560,300,ph('logos/caddy/icon_blue'),'Caddy: proxy reverso',a+.3,b,WB,{s:190});arr(275,445,300,a+.8,b,'#fff');
bub(1000,120,ph('logos/vaultwarden/icon_black'),'Senhas',a+.9,b,VLT,{s:130});bub(1000,330,ph('logos/immich/icon_color'),'Fotos',a+1.1,b,IMM,{s:130});bub(1000,540,ph('logos/uptime_kuma/icon_green'),'Monitor',a+1.3,b,KUM,{s:130});
fly('fotos.seudominio.com?',330,560,170,t('a_recep',1.8),1.2,'#ffffff');arr(675,915,320,t('a_encam',0),b,GRN)}
/* ===== CUIDADOS ===== */
seqRow([[ic('icons/copy_documents'),'3 cópias',GRN],[ph('photos/hardware/hdd/3.5/round_crop_open'),'2 tipos de mídia',GRN],[ic('icons/house'),'1 fora de casa',GRN]],[t('a_321',-.1),t('a_321',1.3),t('a_321',3)],t('a_att',-1.6),340,290);
term(t('a_att',-.1),t('a_expo',-.4),{title:'servidor: atualizar tudo',col:GRN,pages:[{lines:[{t:t('a_att',.2),cm:'# sistema'},{t:t('a_att',.6),cmd:'sudo apt update && sudo apt upgrade -y',mk:'apt upgrade',mt:t('a_att',2.4)},{t:t('a_att',3),out:'14 upgraded, 0 newly installed, 0 to remove',c:'ok'},{t:t('a_att',3.6),cm:'# programas em Docker'},{t:t('a_att',4),cmd:'docker compose pull',mk:'docker compose pull',mt:t('a_att',4.8)},{t:t('a_att',5),cmd:'docker compose up -d'}]}]});
seqRow([[ic('icons/globe'),'Aberto pro mundo',RED,t('a_painel',1.8)],[ph('logos/adguard/home/icon_green'),'Painel do AdGuard',ADG],[ph('logos/wireguard/icon_red'),'Só pela VPN',GRN]],[t('a_expo',1.6),t('a_painel',-.1),t('a_painel',5.4)],t('a_ssh',-.4),340,290);
term(t('a_ssh',-.1),t('a_vale',-.6),{title:'servidor: tentativas de invasão',col:RED,pages:[{lines:[{t:t('a_ssh',.2),cmd:'grep PasswordAuth /etc/ssh/sshd_config'},{t:t('a_ssh',1.6),out:'PasswordAuthentication no',c:'ok',mk:'PasswordAuthentication no',mt:t('a_ssh',2)},{t:t('a_tent',-1.6),cmd:'journalctl -u ssh -f'},{t:t('a_tent',-.2),out:'Invalid user admin from 198.51.100.23',c:'err'},{t:t('a_tent',.4),out:'Invalid user root from 198.51.100.77',c:'err'},{t:t('a_tent',.9),out:'Invalid user test from 203.0.113.140',c:'err'},{t:t('a_tent',1.4),out:'Invalid user oracle from 198.51.100.9',c:'err'},{t:t('a_tent',1.9),out:'Invalid user ubuntu from 203.0.113.61',c:'err'},{t:t('a_tent',2.4),out:'Invalid user pi from 198.51.100.118',c:'err'}]}]});
/* ===== FECHAMENTO ===== */
seqRow([[ph('logos/uptime_kuma/icon_green'),'5º',KUM],[ph('logos/adguard/home/icon_green'),'4º',ADG],[ph('logos/vaultwarden/icon_black'),'3º',VLT],[ph('logos/immich/icon_color'),'2º',IMM],[ph('logos/wireguard/icon_red'),'1º',WG]],[t('a_comenta',.8),t('a_comenta',1.1),t('a_comenta',1.4),t('a_comenta',1.7),t('a_comenta',2)],t('a_comenta',4.6),225,290);
vthumb('foto_ubuntudebian','Ubuntu ou Debian no Servidor?',t('a_ubdeb',-.1),t('a_prox',-.4));
seqRow([[im('logos/docker/icon_blue',130),'Próximo: Docker','#2496ed']],[t('a_prox',.2)],t('a_ate',-.2),420,290);

/* ===== rodapé obrigatório ===== */
tl.to({},{duration:.001},Math.max(DUR,10));window.DROP=DROP;window.DUR=DUR;window.EV=EV;window.READY=true;window.__seek=async t=>{tl.time(t,false)};
