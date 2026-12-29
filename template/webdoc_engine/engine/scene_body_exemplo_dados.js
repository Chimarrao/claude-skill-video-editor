/* Mostruário do kit de dados e siglas (scene_data.js): uma cena a cada 13 s, sem âncoras. É também o teste automático dele.
   No vídeo, troque `slot(n)` pelos instantes da fala e prenda os passos com at:{passo:t('a_x')}. */
const slot=n=>1+n*13,slotEnd=n=>slot(n)+12;
const LAPTOP='icons/laptop',PHONE='icons/mobile_phone',SERVER='photos/hardware/server/storage_rack_units',SPY='icons/detective';
acronym(slot(0),slotEnd(0),'open',[['nc','NCurses',2,'telas no terminal',slot(0)+1.6],['d','Disk',1,'disco',slot(0)+3.2],['u','Usage',1,'uso',slot(0)+4.8]],['Uso do disco, em tela de terminal',slot(0)+6.4]);
acronym(slot(1),slotEnd(1),'rows',[['g','Global',1,'no texto todo',slot(1)+1.2],['re','Regular Expression',[0,8],'padrão de busca',slot(1)+2.8],['p','Print',1,'mostre',slot(1)+4.4]],['Procure no texto todo e mostre',slot(1)+6]);
acronym(slot(2),slotEnd(2),'prompt',[['tl','Too Long',[0,4],'muito longo',slot(2)+1.4],['dr',"Didn't Read",[0,7],'não li',slot(2)+3.2]],['Muito longo, não li',slot(2)+5]);
roundTrip(slot(3),slotEnd(3),{icons:[LAPTOP,SERVER],labels:['Você','Servidor'],talks:[['uptime','no ar há 40 dias'],['ls fotos','320 arquivos']],end:'Pergunta vai, resposta volta'});
wiretap(slot(4),slotEnd(4),{icons:[LAPTOP,SERVER,SPY],lanes:['Por Telnet','Por SSH'],at:{sealed:slot(4)+6}});
tunnel(slot(5),slotEnd(5),{icons:[PHONE,SERVER,'icons/globe',SPY],labels:['Seu celular','Servidor da VPN','Site','Quem está na mesma rede'],sends:['site.com','página']});
paintMix(slot(6),slotEnd(6),{icons:[SPY],sides:['Você','Servidor']});
keyChallenge(slot(7),slotEnd(7),{icons:['icons/key','icons/locked'],labels:['Seu computador','Chave privada','Servidor com a chave pública']});
layerReuse(slot(8),slotEnd(8),{icons:['logos/docker/icon_blue'],hub:'Docker Hub',first:{title:'Imagem do site',layers:['Base: Debian','Servidor web','Seu site']},second:{title:'Imagem do blog',top:'Seu blog'},end:'Só baixou uma camada'});
stackCompare(slot(9),slotEnd(9),{ground:'Seu computador',left:{title:'Máquina virtual',base:['Gerenciador de VMs','dark'],copies:2,rows:[['Kernel próprio','bad'],['Sistema inteiro','bad'],['Programa','app']]},right:{title:'Container',base:['Um kernel para todos','ok'],copies:3,rows:[['Programa','app']]},end:'Um leva o sistema junto, o outro divide'});
familyTree(slot(10),slotEnd(10),{root:['logos/debian/icon_red','Debian'],trunk:['logos/canonical/ubuntu/icon_orange','Ubuntu'],leaves:[['logos/linux_mint/icon_green','Linux Mint'],['logos/zorin/icon_blue','Zorin OS'],['logos/system76/pop_os/icon_teal','Pop!_OS']],end:'O Mint é neto do Debian'});
peerSync(slot(11),slotEnd(11),{icons:['icons/desktop_computer',LAPTOP,PHONE,'logos/syncthing/icon_blue'],labels:['Computador','Notebook','Celular'],files:['foto.jpg','notas.txt'],end:'Direto de um para o outro'});
gatekeeper(slot(12),slotEnd(12),{icons:['icons/globe','logos/adguard/home/icon_green',PHONE],labels:['Internet','Filtro','Seu celular'],items:[['notícia',1],['anúncio',0],['foto',1],['rastreador',0]],end:'Só passa o que você quer'});
detour(slot(13),slotEnd(13),{icons:[PHONE,'icons/satellite_antenna',SERVER,'icons/house'],labels:['Você na rua','CGNAT da operadora','Sua VPS','Sua casa'],sends:['abrir a câmera','imagem'],end:'A VPS faz a ponte'});
stepsOrRamp(slot(14),slotEnd(14),{left:{title:'Versão fixa',icons:['logos/canonical/ubuntu/icon_orange','logos/linux_mint/icon_green','logos/debian/icon_red'],note:'nova versão'},right:{title:'Contínua',icons:['logos/arch_linux/icon_blue','logos/cachyos/icon_teal_on_white_disc'],note:'um pouco por dia'},end:'Os dois avançam, em ritmos diferentes'});
backupRestore(slot(15),slotEnd(15),{icons:[LAPTOP,'photos/hardware/hdd/3.5/round_crop_open'],labels:['Seu computador','HD externo'],files:['fotos','documentos','projetos'],saved:'3 pastas salvas',lost:'apagou tudo',end:'Vira só um contratempo'});

/* ===== rodapé obrigatório ===== */
tl.to({},{duration:.001},Math.max(DUR,10));window.DROP=DROP;window.DUR=DUR;window.EV=EV;window.READY=true;window.__seek=async t=>{tl.time(t,false)};
