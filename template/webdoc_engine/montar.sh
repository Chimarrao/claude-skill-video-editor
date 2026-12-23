#!/bin/bash
# Roda o vídeo inteiro, etapa por etapa, até o rascunho do CapCut. Retomável: rode de novo até "PRONTO"; para no primeiro gate que falhar.
# Uso: bash montar.sh [segundos_por_chamada=150]     (código de saída: 0 pronto · 1 gate reprovou, corrigir · 2 falta tempo, rodar de novo)
cd "$(dirname "$0")"; LIM=${1:-150}; T0=$SECONDS; resta(){ echo $((LIM-SECONDS+T0)); }
export LD_LIBRARY_PATH=$HOME/libs/root/usr/lib/x86_64-linux-gnu NODE_PATH=$HOME/pp/node_modules CAPCUT_DRAFTS_DIR=${CAPCUT_DRAFTS_DIR:-$HOME/mnt/com.lveditor.draft} CAPCUT_RESUME=1
export CHROME=$(find $HOME/pp/browsers -name chrome-headless-shell -type f 2>/dev/null | head -1)
SK=$HOME/mnt/Tecnologia/.claude/skills/animacao-narracao; SLUG=$(python3 -c "import json;print(json.load(open('projeto.json'))['slug'])") || exit 1
para(){ echo "PAROU em: $1"; exit ${2:-1}; }; tempo(){ [ $(resta) -gt ${1:-20} ] || para "tempo da chamada (rode de novo)" 2; }
novo(){ [ ! -e "$1" ] && return 0; for f in "${@:2}"; do [ "$f" -nt "$1" ] && return 0; done; return 1; }   # alvo ausente ou mais velho que as fontes
python3 tr.py $(( $(resta) > 40 ? $(resta)-30 : 10 )) || para "transcrição" 2
cat engine/scene_head.js engine/scene_body.js > /tmp/cena.js && { cmp -s /tmp/cena.js engine/scene.js || cp /tmp/cena.js engine/scene.js; }; node --check engine/scene.js || para "erro de sintaxe na cena"
if novo plan.json engine/scene.js blocks.py anchors.txt transcription.json $( [ -f bad_auto.json ] && echo bad_auto.json ); then tempo 30; cp plan.json /tmp/plan_antes.json 2>/dev/null; python3 build.py || { [ -f plan.json ] && touch -d 2000-01-01 plan.json; para "build.py"; }; fi
if novo .check_ok plan.json engine/scene.js engine/check.mjs; then tempo 60; node engine/check.mjs > check.log 2>&1 && touch .check_ok || { cat check.log; para "gates da cena (check.mjs)"; }; fi
tempo 30; python3 gate_texto_queimado.py $(( $(resta)-25 )) > gate_texto.log; [ $? = 0 ] || { cat gate_texto.log; grep -q "FALHAS 0" gate_texto.log && para "OCR do B-roll incompleto" 2; para "texto queimado no B-roll (--aplicar ou ocr_ok.json)"; }
python3 -c "
import gate_texto_queimado as g,sys
r=set(g.jl(g.REV,[]));f=[c[0] for c in g.clipes() if g.assin(c) not in r]
if f: print('clipes sem revisão visual:',f);sys.exit(1)" || { python3 gate_texto_queimado.py --folha; para "OLHAR as folhas acima e depois: python3 gate_texto_queimado.py --aprovar todos"; }
# janelas da animação: refaz tudo se a cena ou o plano mudaram
H=$(cat engine/scene.js engine/data.js engine/stage.html | sha1sum | cut -d' ' -f1)
if [ "$(cat ov/.cena 2>/dev/null)" != "$H" ]; then mkdir -p ov ov/_velhas; mv ov/w*.mov ov/_velhas/ 2>/dev/null; echo $H > ov/.cena; fi
N=$(python3 -c "import json;print(len(json.load(open('plan.json'))['windows']))")
if [ $(ls ov/w*.mov 2>/dev/null | grep -vc tmp) -lt $N ]; then tempo 40; bash run_win.sh $(( $(resta)-25 )); F=$(ls ov/w*.mov 2>/dev/null | grep -vc tmp); [ $F -ge $N ] || para "janelas $F de $N" 2; fi
[ -s ov/avatar_loop.mov ] || { tempo 60; node engine/ravatar.mjs || { rm -f ov/avatar_loop.mov; para "avatar"; }; }
[ -s fundo_$SLUG.png ] || node engine/bgshot.mjs || para "fundo"
FM=fundo_preenchimento_$SLUG.mp4; DN=$(python3 -c "import json,promo;print(int(json.load(open('plan.json'))['dur']+promo.dur()+60))")
if [ ! -s $FM ] || [ $(ffprobe -v error -show_entries format=duration -of csv=p=0 $FM | cut -d. -f1) -lt $DN ]; then tempo 40; ffmpeg -v error -y -loop 1 -framerate 30 -t 30 -i fundo_$SLUG.png -c:v libx264 -preset veryfast -crf 16 -pix_fmt yuv420p /tmp/f30.mp4 && ffmpeg -v error -y -stream_loop $((DN/30+1)) -i /tmp/f30.mp4 -t $DN -c copy $FM || para "fundo em vídeo"; fi
node engine/ev.mjs >/dev/null || para "ev.mjs"; python3 sfx_mix.py > sfx.log 2>&1 || { tail -3 sfx.log | cut -c1-300; para "sfx_mix.py"; }
python3 mkspec.py || para "mkspec.py"
[ "$SO_ATE_SPEC" = 1 ] && { echo "PRONTO até o spec"; exit 0; }
NOME=$(python3 -c "import promo;print(promo.NOME)")
if [ -e "$CAPCUT_DRAFTS_DIR/$NOME/draft_content.json" ] && [ ! -e .rascunho_liberado ]; then para "já existe um rascunho \"$NOME\" no CapCut: reler as edições dele, guardar cópia e então: touch animacao/.rascunho_liberado"; fi
tempo 30; python3 $SK/scripts/capcut/precopy_media.py capcut_spec.json $(( $(resta)-20 )) > pre.log 2>&1; grep -q "faltam 0" pre.log || { tail -1 pre.log; para "cópia da mídia" 2; }
tempo 30; touch .rascunho_liberado; python3 $SK/scripts/capcut/build_draft.py capcut_spec.json > draft.log 2>&1 || { tail -3 draft.log | cut -c1-300; para "build_draft.py"; }
python3 postprocess_draft.py > post.log 2>&1 || { tail -2 post.log | cut -c1-300; para "postprocess_draft.py"; }; tail -1 post.log; rm -f .rascunho_liberado
echo "PRONTO: rascunho \"$NOME\" no CapCut"
