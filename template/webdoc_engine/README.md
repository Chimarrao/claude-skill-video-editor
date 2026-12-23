# webdoc_engine — motor de animação "A-roll Linux + B-roll 2x + prints com marca-texto" (extraído do vídeo LiberNT)

Aprendido com o feedback do LiberNT (10/12/2026). Regras que o motor força (gates):
1. B-roll SEMPRE a 2x (`SPEED=2.0` em blocks.py); nenhum trecho de fonte repetido (build.py avisa "REPETE").
2. Blocos alternados A (animação sobre o A-roll Linux do kit), F (B-roll, só pílula de rótulo) e P (print de página tela cheia com marca-texto
   amarelo animado). Blocos de ~10–15 s no máximo; `build.py` imprime o maior bloco. Cobertura de B-roll por bom senso (não à risca 2/3).
3. Animação só em blocos A (`fitA` em scene.js desloca ≤6 s ou descarta; `window.DROP` lista o que foi perdido — rodar `engine/check.mjs`).
4. Fundo e avatar = os do KIT (`template/identidade/stage_src.html`): nunca reimplementar à mão. Avatar vai em loop alpha separado
   (`ravatar.mjs`), o do pacote de marca é removido por `postprocess_draft.py`.
5. Whoosh só em entradas de página e carimbos grandes (≤ ~12 no vídeo); demais SFX pop/tick/hit; SFX em trilha separada, volume baixo.
6. Legendas NÃO fazem parte do overlay; ficam em trilha de texto nativa do CapCut (o usuário edita). `postprocess_draft.py` reinjeta as dele
   (extraídas do Timelines/<id>/draft_info.json do rascunho anterior para `legendas_usuario.json`). Formato de legenda nativa na skill: pendente (pós-LiberNT).
7. Prints: `pages/shots.mjs` captura 1920×1080 + retângulos de marca por frase do DOM; não usar páginas com anúncios nem 403.
8. Rascunho: o CapCut lê `Timelines/<id>/draft_info.json`; para refazer, mover a pasta antiga para fora e tirar a entrada de root_meta_info.json.
Fluxo: anchors → blocks.py (PLAN) → build.py → engine/check.mjs → run_win.sh (repetir até completar; ~100 s/janela pesada) → ravatar.mjs, bgshot.mjs
(+filler 600 s), ev.mjs (+SFX) → mkspec.py → precopy_media.py → build_draft.py → postprocess_draft.py.


## Gates adicionais (feedback 2 do LiberNT, 11/12/2026)
- Animação e B-roll NUNCA se misturam, nem com "selo" sobre o B-roll: o build deduz os blocos A (união dos intervalos que a cena registra em `window.IV`) e põe B-roll (2x) nos VÃOS (≥ 2,5 s; vãos menores ficam só com o A-roll). `build.py` sai com erro se um clipe sobrepor A/P.
- Cada grupo de animação é definido por inteiro dentro da cena (início e fim explícitos, termina antes do próximo grupo). Nada de item descartado por cair em B-roll: se `DROP` aparecer no build, reescreva a cena (buracos em grades/linhas já deram bug).
- Selo + texto sempre centralizados (`cstamp`/`ctxt`); cards com número alinhado (flex); barra com rótulo/valor fora da barra (nunca texto sobre a barra).
- Avatar: tag "Lucas", SEM brilho/box-shadow translúcido (no CapCut o alfa translúcido amarelo vira disco amarelo bugado sobre fundo escuro).
- Trilhas separadas no rascunho: `clips` (B-roll), `animacao`, `prints`, `avatar`, `text` (legendas dele), `SFX`. SFX = um segmento por efeito (cortar 1 clique + delete); volume por tipo.
- Logos com ligação com a realidade: IA em programação → logo do Claude (`claude.png`); várias IAs → Claude, GPT, Copilot; imagens → GPT Image, Nano Banana; usar sempre o logo do que é de fato usado, colorido/oficial.
- Blocos A ≤ ~15 s (o build imprime os maiores); janelas do overlay = 1 por bloco (partes só >14 s).

## Gates da rodada 3 (11/12) — LiberNT
- **Logo com contraste**: logos escuros (wine, usb, nvme, gnome, amd, copilot, reactos…) entram em disco claro (#eef2f7); bolhas usam gradiente azul claro, nunca quase-preto. Medir luminância média do PNG (<~90 = escuro).
- **B-roll limpo**: nunca clipe com banner/overlay/texto de terceiros (ex.: "Meet Eagle" no site do Bottles) nem tela preta. Conferir contact sheet de TODOS os clipes (15% e 85%) e luminância média > ~10 antes de montar; fixar in-points com HINTS (`'ancora+offset'`).
- **Nada cobre nada**: `check.mjs` amostra a cada 0,25 s as peças (bolha, rótulo, selo, texto, card) e falha se houver interseção > 300 px². Meta: 0.
- **Setas geométricas**: x1=cx1+S/2+18, x2=cx2−S/2−18 (400→880, S=170: 503→777). Texto sobre a seta centralizado (`ctxt`).
- **Equilíbrio**: grupos centralizados em x=640; item sozinho nasce em 640 e desliza para a posição quando o parceiro chega (`{from:640,at:t}`); o gate acusa >3 s fora do centro.

## Notas (15/12/2026, Windows Modificado)
- Pasta do projeto com ESPACO no nome: os .mjs usam decodeURIComponent(new URL(import.meta.url).pathname) (corrigido).
- Rodape obrigatorio no fim de scene_body.js: `tl.to({},{duration:.001},Math.max(DUR,10));window.DROP=DROP;window.DUR=DUR;window.EV=EV;window.READY=true;window.__seek=async t=>{tl.time(t,false)};` (sem ele o build trava em READY).
- Logos .jpg (hdd, ram): `L()` so monta .png; usar tag <img> propria.
- Par de bolhas que nao entram juntas: a primeira nasce em 640 e desliza (`from:640,at:t`); ambas terminam no mesmo instante (senao o gate de equilibrio acusa).
- Icone de texto (TPM, KEY) com strike fica ilegivel: evitar strike nesses.
- Fontes curtas no HINT: `ALT` em blocks.py = fontes longas de reserva.

- GATE de mídia (15/12/2026): o final do postprocess_draft.py copia ov/avatar_loop.mov para <draft>/media e FALHA (exit 1) se qualquer mídia do rascunho não existir lá; evita o aviso "Media Not Found / Vincular mídia" do CapCut. Só entregar o rascunho com "GATE MÍDIA: ok".

- Ajustes 15/12/2026 (Windows Modificado, feedback do usuario): (1) carimbos/mensagens SEMPRE retos (rotate 0; stamp/cstamp ignoram o parametro rot); (2) NUNCA usar fonte de B-roll com marca d'agua (ex.: IT. Next 3C1n0S0E-k8) - tirar de SRC/ALT e realocar; conferir contact sheet de todo clipe novo (sem legenda queimada, sem logo do canal, sem nome do sistema quando o usuario pedir anonimato); (3) icones: usar o logo real e famoso (BitTorrent roxo; ativador = KMSpico borrado; CachyOS e Puppy em disco branco redondo) - nunca chip de texto quando existe logo; (4) se o usuario pedir, descartar edicoes dele e reconstruir o rascunho do zero.

- Ponto 15/12/2026 (balao pequeno): em bolha pequena NUNCA usar logo com texto/wordmark (ex.: windows_10.png com "Windows 10" fica ilegivel e pequeno). Usar o simbolo SEM texto (windows.png = 4 janelas) e deixar o nome so no rotulo abaixo da bolha. Vale para qualquer marca: bolha = so o simbolo.

- Ponto 15/12/2026 (bolha "Quem mexeu?"): a interrogacao como glifo de texto amarelo solto ficou estranha (parece texto, nao icone). Para conceito abstrato (duvida, quem, por que) NAO usar glifo de texto (?, !, KEY); usar um icone desenhado/oficial no mesmo estilo das outras bolhas (ex.: lupa, pessoa/silhueta com interrogacao, cadeado), com contorno e cor coerentes. Pendente: confirmar com o usuario qual icone prefere para "quem mexeu" na proxima vez.

- Ponto 15/12/2026 (bolha "Mudancas depois"): o "+" ficou minusculo no centro da bolha. Icone de bolha deve preencher ~55-65% do diametro (em S=170: 95-110 px); simbolo pequeno (+, setas, pontos) nunca em tamanho de texto — aumentar ou usar icone desenhado maior. Gate sugerido: conferir no contact sheet que nenhum icone de bolha ocupe menos de ~40% do diametro.

- Ponto 15/12/2026 (Cortana / OneDrive): (1) a Cortana saiu como chip de texto "C"; usar o LOGO oficial da Cortana (circulo azul) - obter o png e salvar em assets/logos (cortana.png). Regra geral: se a marca tem logo oficial, baixar e usar; chip de texto so em ultimo caso e avisando o usuario. (2) OneDrive: usar a versao do logo PREENCHIDA (nuvem cheia/solida, azul), nao o contorno/vazado (microsoftonedrive.png ficou fino e some na bolha com o X vermelho). Preferir variante solida e colorida de qualquer logo que sera riscado (strike).

- Ponto 15/12/2026 (SmartScreen): saiu como chip de texto "SS"; falta o logo (escudo azul do Microsoft Defender SmartScreen). Mesma regra: todo item citado que tenha logo/icone reconhecivel (Cortana, SmartScreen, Recuperacao, etc.) deve ter o icone oficial; chips de texto ("C", "SS", "REC", "KEY", "PUP", "CACHY") sao proibidos quando existe logo. Antes de montar, listar as bolhas que ficaram sem logo e buscar todas.

- Ponto 15/12/2026 (bolha "Ferramentas mexem"): o "+" amarelo nao tem sentido para "ferramentas que mexem na ISO". O icone precisa ter LIGACAO COM A REALIDADE do que e dito: para ferramentas/modificacao, usar icone de ferramenta (chave inglesa, engrenagem, ou logo real da ferramenta quando citada); nunca simbolo generico (+, ?, !) so para preencher a bolha. Se nao houver logo/icone que represente o conceito, trocar o layout da cena (so rotulo/texto) em vez de inventar icone sem sentido.

- Ponto 15/12/2026 (Doctor Web): o logo certo e a aranha preta sobre fundo verde (assets/logos_oficiais/drweb.png) - nao chip de texto "DW". Biblioteca de logos conferidos/aprovados pelo usuario: assets/logos_oficiais/ (drweb, bittorrent roxo, cachyos, puppy, ativador KMSpico borrado). Copiar para engine/assets/logos do projeto antes de montar e acrescentar la todo logo novo aprovado.

- Ponto 15/12/2026 (rotulo "Windows 10 por torrent"): o rotulo ficou com fonte menor/diferente do vizinho ("Doctor Web . 2023") porque a cena passou fs:26 so nele. Regra: todos os rotulos de bolha de uma mesma cena (e do video inteiro) usam o MESMO tamanho/fonte (fs padrao 34); nunca reduzir fs para caber - encurtar o texto (ex.: "Win 10 via torrent" / "Windows 10 pirata") ou quebrar em 2 linhas. Gate sugerido: falhar se bub() tiver fs diferente do padrao.

- GATE texto queimado (15/12/2026): `gate_texto_queimado.py` (OCR tesseract, amostra cada clipe a cada 1,5 s da fonte; falha se houver palavra GRANDE >=6% da altura e mais larga que alta = banner/legenda de outro YouTuber; UI do sistema tem fonte <=2%). Rodar apos build.py e ANTES de render/rascunho; retomavel (cache /tmp/ocrgate.json), repetir ate "faltam 0". Passou "WHAT IS SAFE TO DISABLE?" (fonte V 106-132) e "HOT" (fonte A 7-24) so porque a conferencia era 5 quadros por clipe; agora e OCR denso + BAD por fonte.
- Ponto 15/12/2026 (bolha "COPIA"): chip de texto "COPIA" proibido; usar icone de copia/duplicar (dois documentos sobrepostos) - desenhar em SVG no estilo das outras bolhas.
- Ponto 15/12/2026 (HD / SSD): foto do HD ficou cortada em oval estranha (imj sem cover/centralizacao) e o SSD ficou como chip de texto "SSD". Fotos de hardware (HD, SSD, RAM) devem preencher o circulo (object-fit:cover; object-position:center; foto recortada quadrada, objeto inteiro visivel) e cada item citado tem a sua foto/icone real (SSD = foto de SSD 2.5"/NVMe). Nunca um lado com foto e o outro com texto na comparacao.
- Ponto 15/12/2026 (rotulo de novo menor): "Link de video, torrent, Drive" saiu com fonte menor. Reforco: fs padrao em TODO rotulo; texto longo -> quebra em 2 linhas ou encurta; implementar gate no check.mjs que falha se fs de bub != 34.
- Ponto 15/12/2026 (animacao do hash): a cena "Hash SHA-256: impressao digital" com glifo "#" e fraca. Fazer animacao real: arquivo (icone de arquivo/ISO) -> caixa "SHA-256" -> sequencia hexadecimal de 64 caracteres aparecendo; depois comparar com o hash do site oficial: iguais = check verde, diferentes (1 caractere muda) = X vermelho destacando o caractere diferente. Regra geral: conceito tecnico citado na fala (hash, checksum) merece animacao que MOSTRA o mecanismo, nao um icone com texto.
- B-roll SSD bom (fonte A rw6qk_ljH-A): usar so 0-8 s e 24-34 s; 8-24 tem "HOT"/bateria queimados, 34-60 tem "Purchasing Links in Video Description", 64+ e site. BAD por fonte esta em blocks.py do projeto Windows Modificado.


## Rodada Windows Modificado (16/12/2026) — o que o motor agora FORÇA (e o que conferir sem o usuário apontar)
- `engine/scene_head.js` (copiar para o projeto; scene.js = scene_head.js + scene_body.js) tem gates que o `check.mjs` imprime e FALHA:
  ÍCONE-TEXTO (bolha sem <img>/<svg> — chips "C", "SS", "KEY", "?" , "+" proibidos), RÓTULO com fonte fora do padrão (LBL_FS=30 em toda bolha;
  texto longo quebra em 2 linhas, max 320 px), ÍCONE PEQUENO (<50% da bolha). Fotos (HD, SSD, RAM, logos quadrados) usam `ph('nome')` = preenche o círculo.
- Ícones de conceito: pacote offline `npm pack @iconify-json/fluent-emoji-flat @iconify-json/fluent-color @iconify-json/logos @iconify-json/simple-icons`
  (a API do iconify é bloqueada) -> cairosvg 512 px. Já prontos em assets/icones_conceito/ (e_*.png: lupa, tesoura, jornal, balança, cadeado, PC, detetive,
  engrenagem, ferramentas, boia, vilão, foguete, caixa, chave, joystick, disco, check...). Logos: assets/logos_oficiais/ (cortana, onedrive_cheio,
  smartscreen, windows10_simbolo, links_trio, copia, foto_hd/ssd/ram, drweb, bittorrent roxo, cachyos, puppy, ativador borrado).
- Conceito técnico falado = animação do mecanismo (ex.: hashScene em scene_body.js do Windows Modificado: ISO -> SHA-256 -> hex digitado -> compara com o
  hash do site oficial -> check verde + IGUAL = ORIGINAL). Nunca um glifo "#" numa bolha.
- B-roll: `FIXED` em blocks.py = trechos que o usuário escolheu à mão no CapCut (ler o rascunho dele antes de refazer e fixar; build.py respeita).
  `gate_texto_queimado.py` (OCR) roda até "FALHAS 0": o que for UI ampliada (regedit, Configurações, logo de boot) vai para `ocr_ok.json` DEPOIS de olhar
  o quadro; o resto vira BAD. O OCR NÃO pega tudo (ex.: "APPS TO KEEP ENABLED" estilizado no V): sempre montar contact sheet de TODOS os clipes (4 quadros)
  e olhar; para fonte suspeita, sheet denso a cada 3 s e marcar BAD por faixa. Vídeo promocional oficial com frases de marketing também sai (texto só o nosso).
- Rascunho: antes de sobrescrever, copiar os JSONs do rascunho para `<projeto>/_backup_rascunho_<data>`; mover w*.mov antigos de media/ para
  `<drafts>/_lixo_para_apagar_<video>` (o precopy só compara tamanho).

- Ajuste 16/12/2026 (cena do hash): o hex verde com `textShadow` verde translúcido (brilho) virou MANCHA no CapCut (o CapCut trata mal pixels coloridos
  semitransparentes do ProRes alpha; o ffmpeg compõe certo, por isso a conferência por ffmpeg não pega). Regra: nada de glow/sombra COLORIDA translúcida no
  overlay — só sombra preta ou painel opaco (ex.: hex dentro de caixa #08111f com borda verde). Gate no check.mjs: "BRILHO-COLORIDO".
- Trocar um trecho só (ajuste pontual): `node engine/rwin_one.mjs <frame_ini> <frame_fim> <saida.mov>` (frames = round(t*30) das janelas do plan.json;
  dividir em partes de ~220 quadros por chamada) e juntar RECODIFICANDO (concat filter + prores_ks 4444 alpha). Concat com `-c copy` quebra o tempo da 2ª parte.
  Entregar como ajusteN.mov na pasta do vídeo, cobrindo exatamente as janelas wNNN substituídas, e dizer quais janelas e o ponto de início.
- Ajuste pontual (21/12/2026): entregar SEMPRE como `ajusteN.mp4` na pasta do vídeo (1920x1080, composto sobre o fundo A-roll, com o `rwin_one.mjs` + ffmpeg overlay), N sequencial. Linha de ícones (`seqRow`) com 5 itens: espaçamento ≤260 e rótulos curtos, senão estoura a tela/sobrepõe (gate SOBREPOSIÇÕES pega o rótulo; o estouro lateral conferir olhando um frame).

## Pré-edição sem áudio (aprendizado 21/12)
1. Baixar B-roll 1080p (`scripts/broll/download_1080.sh`), nunca <1080.
2. Escrever `anchors.txt` e validar com `python3 anchors_texto.py "<narração>.txt"` (frases na ordem; nada FALTA).
3. `projeto.json` define nome/slug/promo ("vps"|"anuncio"|null) e `promo_apos` (frase falada antes da propaganda); os scripts leem tudo via `promo.py` — sem caminhos fixos de projeto.
4. Logos novas: PNG oficial em `assets/logos_oficiais`, conferidas com `logo_sheet.py` (fundo claro e escuro) e registradas no DB com sufixo `_oficial`; copiar para `engine/assets/logos` do projeto.
5. Escrever `scene_body.js` por âncora (rodapé obrigatório) e `blocks.py` com HINTS (chutes) para refinar quando houver áudio.
6. Todo ajuste pontual vira gate/regra na skill e commit.

## Setas (feedback 21/12): usar com moderação, mas nunca esquecer
- Sempre que a fala encadeia causa→efeito, antes→depois, A leva a B (versões, evolução, "do X pro Y", kernel→bloqueio), desenhar a seta `arr` entre as bolhas: `seqRow(items,tt,te,sp,cy,1)` (6º argumento = setas; só linhas de 2–3 itens; aparecem quando o último item entra).
- Não usar em listas sem relação de sequência. Nunca glifo de seta no texto.
- Ao montar `scene_body.js` de um vídeo novo, revisar as linhas de 2–3 bolhas e marcar com `,1` as que são sequência.

## CLASSIFICAÇÃO AUTOMÁTICA DO ROTEIRO (feedback 21/12) — o usuário NÃO diz o tipo; a skill descobre
Ao receber um roteiro (narração .txt/.odt), ANTES de escrever `anchors.txt`/`scene_body.js`, ler e marcar trecho a trecho:
- **ROUND / comparativo** — a fala diz "Round N", "ponto pro X", "placar", "X contra Y", "A vs B", e termina cada bloco com veredito → usar o KIT ROUNDS (abaixo).
- **WEBDOC** — narrativa/explicação (história, ficha técnica, "por que existe", cronologia, números) → bolhas, fichas (`spec`), selos, setas.
- **PERFIL / veredito final** — "se você é X, instale Y" → `seqRow(...,1)` (perfil → distro, com seta).
- **LISTA "pra quem é"** (um item por distro/produto com selo "PRA QUEM: …") → ficha + `cstamp`.
Um vídeo costuma ser MIX (ex.: LMDE vs Mint = base webdoc + 5 rounds + perfis; Ubuntu×Debian servidor = webdoc + 5 rounds + ritual; Distros 2027 = webdoc/lista). Registrar a classificação em `PRE_EDICAO.md` (tabela trecho → tipo) e conferir contra o roteiro antes de montar.

### KIT ROUNDS (em `engine/scene_head.js`, mesmo visual das bolhas/setas)
- `const A=SIDE('logo','NOME',cor), B=SIDE(...)` (logo oficial dentro de disco; cor por lado; nome em maiúsculas).
- `roundCard(n,'Tema','subtítulo',A,B,t0,t1)` — cartela do round: discos nas pontas, "ROUND N" grande no centro, tema âmbar. Abre com a fala "Round N"; fecha antes do 1º conteúdo (`Math.min(t(a_rN,3.2),t(primeiro,-.5))`).
- Conteúdo do round = bolhas/`seqRow` com borda na cor do lado que fala. Comparação direta usa `seqRow(...,'vs')` (selo VS redondo entre as bolhas); sequência/causa usa `seqRow(...,1)` (seta desenhada).
- `verdict(n,'Tema',A,B,placarA,placarB,'A'|'B'|'=',null,t0,t1)` — placar corrente (discos, números grandes, perdedor escurecido) + selo RETO "PONTO: X" (ou EMPATE); entra quando a fala dá o veredito.
- `scoreStrip(rows,t0,t1,y)` — uma carta por round. Abertura: `rows=[{name,q:true}…]` (pontos de interrogação); final: `{name,win:SIDE,t:tempo}` revelando um a um; o selo "N x M PARA X" vai embaixo (`cstamp(...,470)`).
- Gates iguais (sobreposição, equilíbrio, brilho colorido, glifo de seta). Nada de carimbo torto.

### KIT TERMINAL (motor novo, 22/12) — `term(t0,t1,opts)` em `engine/scene_head.js`
Janela de terminal no estilo novo: opaca (sem brilho colorido), barra com 3 pontos, JetBrains Mono, borda na cor do tema/lado, centrada, digitação do comando (clip em passos), saída linha a linha (`c:'ok|warn|err|dim'`), marca-texto de uma cor (`mk`/`mt`: realça o termo na hora em que é falado) e PÁGINAS (cada passo troca o conteúdo; sem rolagem).
- Um terminal: `term(t('a_x',-.3),t('a_y',-.5),{title:'deploy@servidor: ~',col:GRN,pages:[{lines:[{t:t('a_x',.3),cm:'# 1. atualizar'},{t:..,cmd:'sudo apt update',mk:'apt update',mt:t('a_x',1.2)},{t:..,out:'Done',c:'ok'}]}]})`
- Dois terminais lado a lado (mesmo comando nos dois lados, ex. Ubuntu × Debian): duas chamadas com `x:50`/`x:660`, `w:570`, `fs:21`, cor de cada lado.
- Limites avisados pelo gate (DROP): linha longa (>~58 car. com prompt), página com mais linhas que a janela. Use `# comentário` (cm) para "passo N".
- `mock_gates.sh "<narração>.txt"` roda todos os gates sem áudio, com tempos simulados; renderizar stills com `still` (janelas curtas no mock são normais).
