# Motor webdoc

Monta um vídeo com três tipos de bloco que nunca aparecem juntos: animação sobre o fundo padrão (A), B-roll (F) e página com marca-texto (P).
A saída é um rascunho do CapCut com tudo em trilhas separadas. Opcionalmente, também um projeto do Kdenlive.

## Fluxo

| Passo | Comando | O que faz |
|---|---|---|
| 1 | `new_project.sh "<pasta do vídeo>" <Slug> [promo] ["frase antes da propaganda"]` | cria `animacao/` com o motor completo |
| 2 | `transcribe.py` | transcreve `pronto.wav` com tempo por palavra; repetir até "transcrição completa" |
| 3 | `broll_sheets.py`, `broll_sheets.py <letras>` | folhas de contato para escolher os trechos |
| 4 | editar `anchors.txt`, `blocks.py` e `engine/scene_body.js` | é tudo o que muda de um vídeo para outro |
| 5 | `assemble.sh [segundos]` | roda o resto; repetir enquanto sair com código 2 |

`assemble.sh`: plano → gates da cena → texto queimado → render → avatar e fundo → efeitos → receita → cópia da mídia → rascunho.
Códigos de saída: 0 pronto, 1 gate reprovou (corrigir), 2 faltou tempo (rodar de novo).
Sem áudio ainda: `anchors.py narracao.txt` confere as âncoras e `mock_gates.sh narracao.txt` roda os gates com tempos simulados.

### Arquivos

| Arquivo | Papel |
|---|---|
| `projeto.json` | nome, slug, propaganda (`promo`, `promo_apos`) — a menção curta é `mencao_vps` — ou `null` para vídeo sem propaganda |
| `blocks.py` | fontes de B-roll (`SRC`), fontes com gente (`PEOPLE`), reservas (`ALT`), trechos proibidos (`BAD`), escolhas do usuário (`FIXED`), dicas (`HINTS`), páginas (`PAGES`) |
| `project.py`, `anchors.py`, `promo.py`, `timeline.py` | caminhos e configuração; frases e tempos; corte da propaganda; distribuição dos blocos |
| `build.py`, `make_spec.py`, `postprocess_draft.py` | plano; receita do CapCut; trilhas, avatar, efeitos e legendas |
| `sync_images.py` | copia do catálogo as imagens citadas na cena e mede cada uma |
| `page_camera.py` | aproximação do print de página, sem cortar texto |
| `gate_stock_use.py` | clipe de banco repetido, em sequência ou sem motivo ligado à fala |
| `gate_broll_quality.py`, `gate_burned_text.py` | resolução; texto, selo e rabisco de terceiros |
| `gate_static_clips.py`, `gate_edge_strips.py` | clipe parado; barra de máquina virtual sobrando na borda |
| `transitions.py`, `engine/transitions.js`, `engine/rtrans.mjs` | transições do vídeo, numa trilha própria: onde entram, o desenho e a gravação |
| `gate_watermark.py`, `gate_reused_broll.py` | logo de outro canal parada no canto; aviso de trecho que já saiu em outro vídeo |
| `gate_subject.py` | aviso: B-roll que talvez não mostre o que é dito (nome ou versão) |
| `gate_credits.py`, `origins.py` | `links_broll.txt` igual ao plano; de que vídeo saiu cada recorte |
| `gate_draft.py` | o rascunho montado é o que foi planejado |
| `brand_names.py` | nomes com logo na base, usados pelo `check.mjs` e pelo aviso de assunto |
| `config.json`, `style.py` | preferências do canal copiadas da skill; o `style.py` aplica cores, fundo, avatar e fontes |
| `frame_recording.py`, `engine/frame_recording.mjs` | gravação de sistema real na moldura do canal, com a versão embaixo |
| `engine/scene_data.js` | kit de dados e siglas, juntado entre o `scene_head.js` e o `scene_body.js` |
| `gate_real_resolution.py` | 1080p só no nome: vídeo ampliado de 720p ou 480p |

### Kdenlive (desligado por padrão)

`EXPORT_KDENLIVE=1 bash assemble.sh` grava `<rascunho>/<nome>.kdenlive` além do CapCut, com as mesmas trilhas, cortes, velocidades, volumes,
transparência e legendas. De um rascunho pronto: `scripts/kdenlive/export_kdenlive.py "<pasta do rascunho>"`.
Para abrir em outro computador: `KDENLIVE_PATH_MAP="/pasta/daqui=/pasta/de/la"`. O tamanho da letra das legendas é estimado.

## Regras que os gates cobram

**Blocos.** Animação e B-roll nunca na mesma tela. Blocos de animação de até ~15 s. Nenhum trecho de fonte repetido. Janela de animação não atravessa
a propaganda: deixe pelo menos `MIN_F` segundos de vão em volta dela.

**B-roll.** Sempre 1080p: nunca ampliar; 4K se converte com `scripts/broll/convert_to_1080.sh`. Tela gravada e mão trabalhando a 2x; gente, clipe de banco (`banco_*`), objeto e lugar vazio a 1,5x ou 1,2x (quarto campo do `HINTS`). Clipe de banco não repete nem vai em sequência (`gate_stock_use.py`). Sem marca d'água,
legenda, selo ou rabisco de outro autor.
- `gate_burned_text.py` lê todos os clipes e exige a revisão visual das folhas (`--sheets`, depois `--approve`). O OCR não vê tudo: olhe as folhas. `overlay_check.py` separa o que é da cena do que foi colado na edição: etiqueta, placa e tela andam com a câmera (ou estão iguais o plano inteiro) e passam; legenda, título, selo e crédito ficam parados ou entram e saem, e reprovam. Limite: título fixo durante um plano inteiro sem movimento só aparece nas folhas.
- `make_spec.py` corta em dois o clipe que atravessa a propaganda e bloqueia o rascunho se sobrar um vão maior que `clipe_minimo` só com o fundo na tela.
- As folhas trazem a fala embaixo de cada clipe. Confira clipe a clipe se a imagem MOSTRA o que é dito (sistema, versão, programa certo): limpo e errado também reprova.
- `gate_real_resolution.py` mede o detalhe da imagem, não a etiqueta do arquivo. Rode `--file VÍDEO...` logo depois de baixar: fonte ampliada se troca antes de escolher trechos.
- `check.mjs` reprova nome escrito na tela sem a logo quando ela existe na base. Em `steps`, use `{logo:'...'}`; em `chip`, o primeiro argumento. Sem logo de propósito: `LOGO_OK` no `blocks.py`.
- `gate_subject.py` roda junto com as folhas e só avisa: confira na folha cada clipe apontado.
- `gate_credits.py --write` roda na montagem e corrige o `links_broll.txt`; para se o canal for desconhecido.
- `gate_draft.py` relê o rascunho logo depois de montar (tempos, trilhas, avatar, legenda, cópias). Não use em rascunho que o usuário já editou.
- `gate_static_clips.py` reprova B-roll imóvel por mais de 3 s do vídeo final. Exceção olhada: `STATIC_OK` no `blocks.py`.
- `gate_edge_strips.py` acusa a barra da máquina virtual no topo ou no pé; `--fix` recorta a borda e grava uma fonte nova. Exceção olhada: `EDGE_OK`. Crédito do `links_broll.txt` continua sendo o do vídeo original.
- Assunto muda no meio de um bloco longo: divida com `CUTS` e escolha um trecho para cada parte.
- Texto legítimo da interface vai para `ocr_ok.json` depois de olhado; o resto vai para `BAD`.

**Imagens.** Vêm do catálogo da skill (seção abaixo). O gate reprova logo cortada pelo círculo (`LOGOCUT`) e logo com menos de 500 px (`LOGOLOW`).

**Composição.** Grupos centralizados em x=640: item sozinho nasce no centro e desliza quando o par chega (`{from:640,at:t}`). Nenhuma peça sobre a outra.
Carimbos sempre retos. Rótulos com o mesmo tamanho em todo o vídeo; texto longo quebra em 2 linhas ou é encurtado.

**Bolhas.** Só o símbolo da marca, preenchendo mais da metade do círculo, na cor oficial; versão preenchida quando for riscada. Nunca letra solta
("C", "?", "+") nem wordmark. O ícone tem ligação com o que é dito. Numa comparação, os dois lados têm o mesmo tipo de imagem.

**Cor.** Nada de brilho ou sombra colorida translúcida: o CapCut transforma em mancha. Só sombra preta ou painel opaco.

**Som.** Whoosh só quando algo se destaca (até ~12 por vídeo). Um segmento por efeito, em trilha separada e volume baixo.

**Rascunho sem acesso ao CapCut.** Com `CAPCUT_DRAFTS_DIR=<outra pasta>` o rascunho sai completo nela (mídia junto); basta mover a pasta do projeto para a de
rascunhos do CapCut. `CAPCUT_DRAFT_ROOT_STR` é o caminho final no Mac.

**Rascunho.** Antes de refazer, ler o rascunho atual do usuário e guardar uma cópia. As legendas dele (`legendas_usuario.json`) têm prioridade sobre as
automáticas. O último gate confere se toda mídia citada existe.

**Gravar o próprio B-roll.** Programa livre que roda em servidor (painel web) sai melhor gravado do que baixado: sem webcam, sem marca de canal, em português e
mostrando exatamente a fala. Rode o programa num ambiente descartável, com dados fictícios (`.exemplo`, `203.0.113.x`, `192.168.0.x`), e grave quadro a quadro com o
Chrome em 1280x720 com escala 1,5. Guarde o arquivo com o DOBRO da duração (`setpts=2*PTS`): a 2x ele passa na velocidade natural. Nome: `gravacao_de_programa - cena.mp4`. O começo `gravacao_` faz o gate de texto pular o arquivo (a tela é nossa), e a parte antes do hífen nunca pode ter 11 letras, que é o tamanho do código do YouTube: entraria nos créditos.

## Imagens

`images/public/logos/<empresa>/<produto>/<versão>/<layout>_<cor>.png`, com `photos/` e `icons/` na mesma ideia.
Layouts: `icon` (símbolo), `icon_wordmark_right` (escrita ao lado), `icon_wordmark_below` (escrita abaixo), `wordmark` (só a escrita).

| Uso | Escolha |
|---|---|
| bolha | `icon` |
| cartão ou ficha | `icon_wordmark_below`, senão `icon` |
| título ou barra larga | `icon_wordmark_right`, senão `wordmark` |

Na cena, cite o apelido (`'debian'`), a pasta (`'microsoft/windows/10'`, e a melhor variação é escolhida) ou o caminho completo.
- `scripts/images/image_catalog.py find windows 10` lista as variações; `pick <nome> --use header` mostra a escolhida.
- `image_catalog.py add arquivo.png logos/<empresa>/icon_<cor>` inclui (recusa menos de 500 px); `check` confere tudo.
- Logo nova: conferir em fundo claro e escuro com `scripts/logos/logo_sheet.py` antes de incluir. Candidatas: `scripts/logos/search_commons_logo.py`.
- Foto de peça de computador: escolher pela época e pelo tamanho falados (pente antigo para pouca memória, atual para muita).

## Peças da cena (`engine/scene_head.js`)

- **Rodapé obrigatório** no fim de `scene_body.js`: já vem no modelo criado por `new_project.sh`.
- **Setas** (`arr`, ou `seqRow(itens,t0,t1,sp,cy,1)`): sempre que a fala encadeia antes → depois ou causa → efeito, em linhas de 2 ou 3 itens. Nunca glifo
  de seta no texto. Linha de 5 itens: espaçamento de até 260 e rótulos curtos.
- **Conceito técnico falado** (hash, tamanho de página de memória...) pede animação que mostra o mecanismo, não um ícone com texto.
- **Lista**: `place('1º LUGAR','logo','Nome',t0,t1,cor)` abre cada item; `steps(t0,t1,y,'TÍTULO',[['Texto',instante,cor,risca?],...])` liga etapas por
  setas; `vthumb('foto_capa','Título do vídeo',t0,t1)` mostra a capa de um vídeo do canal citado na fala (baixe com `yt-dlp --write-thumbnail`).
- **Mecanismo** (como algo funciona por dentro): dois nós com `bub`, um fio `wire`, pílulas que vão e voltam com `fly` (pedido, resposta, erro), painel que troca
  de texto com `swap` (senha legível no aparelho, embaralhada no servidor) e `beats` (faixa de batimentos que fica vermelha na queda). Exemplo completo:
  `scene_body_exemplo_mecanismos.js`.
- **Siglas** `acronym(t0,t1,estilo,partes,[frase,instante])`: toda sigla ou comando abreviado que a fala explica (cd, sudo, grep, SSH, VPN). Partes: `['nc','NCurses',2,'telas no terminal',t('a_x')]`
  = letras, palavra em inglês, letras acesas (quantas do começo, ou lista de posições), português e o instante da fala. Estilos aprovados, escolher pelo caso: `'open'` (a palavra se abre; até 4 grupos),
  `'rows'` (uma linha por grupo; até 3, bom para palavras longas), `'prompt'` (digitado no terminal; bom para comando). Variar ao longo do vídeo. Confira a origem da sigla numa fonte antes de escrever.
- **Dados** (`engine/scene_data.js`): 13 cenas prontas que mostram o dado andando. Todas são `(t0,t1,opções)`; `at:{passo:t('a_x')}` prende um passo à fala e os outros seguem no ritmo padrão.
  Copie a chamada de `scene_body_exemplo_dados.js` (mostruário, com todas as opções) e troque textos, ícones e tempos. Duração: reserve de 8 a 11 s; falta de tempo vira DROP com os segundos que faltam.

  | Cena | Mostra | Serve para | Passos de `at` |
  |---|---|---|---|
  | `roundTrip` | pergunta vai, resposta volta | SSH, site, API | `ask1` `answer1` `ask2`... `end` |
  | `wiretap` | o mesmo segredo aberto e cifrado, com alguém escutando | Telnet x SSH, Wi-Fi público | `open` `sealed` |
  | `tunnel` | o dado vira rabisco dentro do túnel | VPN, túnel SSH | `enter` `leave` `back` |
  | `paintMix` | troca de chaves pela mistura de tintas | Diffie-Hellman | `base` `secret` `trade` `same` |
  | `keyChallenge` | desafio, assinatura, chave que não sai de casa | SSH, WireGuard, login sem senha | `ask` `sign` `end` |
  | `layerReuse` | a segunda imagem só baixa o que falta | Docker, OSTree, Flatpak | `first` `reuse` `last` `end` |
  | `stackCompare` | duas pilhas e o tempo de ligar | VM x container | `stacks` `start` `end` |
  | `familyTree` | quem nasceu de quem | famílias de distros, forks | `trunk` `leaf1`... `end` |
  | `peerSync` | um arquivo chega a dois aparelhos | Syncthing, KDE Connect | `first` `second` `end` |
  | `gatekeeper` | o que serve passa, o resto volta | firewall, AdGuard, fail2ban | `item1`... `end` |
  | `detour` | caminho barrado e o desvio pela ponte | CGNAT com VPS, proxy | `direct` `blocked` `bridge` `through` `back` `end` |
  | `stepsOrRamp` | saltos x subida contínua | versão fixa x rolling release | `lines` `end` |
  | `backupRestore` | copia, perde tudo, recupera | backup, snapshot | `copy` `crash` `restore` `end` |

  Uma cena de dados não repete no mesmo vídeo com os mesmos textos. Números e nomes dentro dela saem da fala.
- **Comando em sistema real** (vídeo que ensina comando): a fala abre com o terminal desenhado (`term`, `keys`, siglas); quando detalha o comando, corta para a gravação do sistema de verdade.
  A gravação nunca ocupa a tela toda: `python3 frame_recording.py gravação.mp4` põe na moldura (cantos arredondados, sem borda) com a chamada embaixo: programa e versão na placa, sistema ao lado.
  Os textos vêm só do `.json` que a máquina filmada gravou junto; sem ele o script para. Tela real em 1080p, letra grande (28 ou mais na gravação, porque a moldura reduz 22%).
- **Terminal** `term(t0,t1,opts)`: abre no tamanho máximo e rola conforme entram comandos, com a barra lateral. Passos: `{t,cm}` comentário, `{t,cmd,mk,mt}`
  comando com marca-texto no instante `mt`, `{t,out,c:'ok|warn|err|dim'}` saída.
  `term(t('a_x',-.3),t('a_y',-.5),{title:'deploy@servidor: ~',col:GRN,pages:[{lines:[{t:t('a_x'),cmd:'sudo apt update',mk:'apt update',mt:t('a_x',1)}]}]})`
  Dois lado a lado: `x:50` e `x:660`, com `w:570` e `fs:21`.
- **Rounds**: `SIDE('logo','NOME',cor)`, `roundCard(n,'Tema','subtítulo',A,B,t0,t1)`, conteúdo com a cor do lado que fala, `seqRow(...,'vs')` para comparação
  direta, `verdict(n,'Tema',A,B,placarA,placarB,'A'|'B'|'=',null,t0,t1)` e `scoreStrip(linhas,t0,t1,y)`.

## Classificação do roteiro

O usuário não informa o tipo: leia a narração antes de escrever as âncoras e marque trecho a trecho, registrando em `PRE_EDICAO.md`.

| Sinal na fala | Peças |
|---|---|
| "round", "ponto pro", "placar", "X contra Y" | kit rounds |
| história, ficha técnica, cronologia, números | bolhas, fichas, selos, setas |
| "se você é X, use Y" | `seqRow(...,1)`: perfil → produto |
| um item por produto, "pra quem é" | ficha + `cstamp` |

Um vídeo costuma misturar vários.

## Ajuste pontual

Entregar como `ajusteN.mp4` na pasta do vídeo, em 1920x1080, já sobre o fundo padrão, dizendo quais janelas substitui e o ponto de início.
`node engine/rwin_one.mjs <quadro inicial> <quadro final> <saida.mov>` renderiza só um trecho. Ao juntar partes, recodificar: com `-c copy` o tempo quebra.
Todo ajuste vira regra ou gate na skill, com commit.
