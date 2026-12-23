#!/bin/bash
# PRÉ-EDIÇÃO SEM ÁUDIO: roda os gates da cena (sobreposição, equilíbrio, brilho, setas, terminal) com tempos SIMULADOS
# (posição % da frase na narração × duração estimada). Uso: bash mock_gates.sh "<narração>.txt" [duração_s=620]
# Gera engine/*_mock* (apagáveis). Os tempos reais vêm depois, com o áudio.
export LD_LIBRARY_PATH=$HOME/libs/root/usr/lib/x86_64-linux-gnu NODE_PATH=$HOME/pp/node_modules CHROME=$(find $HOME/pp/browsers -name chrome-headless-shell -type f | head -1)
cd "$(dirname "$0")"; DUR=${2:-620}
python3 medir_logos.py && cat engine/scene_head.js engine/scene_body.js > engine/scene.js && node --check engine/scene.js || exit 1
python3 anchors_texto.py "$1" | python3 -c "
import sys,re,json
T={}
for l in sys.stdin:
    m=re.match(r'(a_\w+)\s+([\d.]+)%',l)
    if m:T[m.group(1)]=round(float(m.group(2))*$DUR/100,2)
open('engine/data_mock.js','w').write('window.D='+json.dumps({'END':$DUR,'DUR':$DUR+6,'T':T,'BLK':[],'WORDS':[],'PAGES':{}})+';')
print(len(T),'âncoras simuladas')"
sed 's#data.js#data_mock.js#' engine/stage.html > engine/stage_mock.html
sed 's#stage.html#stage_mock.html#g' engine/check.mjs > engine/check_mock.mjs
timeout 170 node engine/check_mock.mjs
