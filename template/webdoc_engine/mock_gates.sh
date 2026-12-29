#!/usr/bin/env bash
# Pré-edição sem áudio: roda os gates da cena com tempos SIMULADOS (posição da frase no texto x duração estimada).
# Os arquivos *_mock* que ele cria em engine/ podem ser apagados. Os tempos reais vêm depois, com o áudio.
#
# Uso: mock_gates.sh "<narração>.txt" [duração em segundos=620]
set -euo pipefail

narration="$(cd "$(dirname "${1:?texto da narração}")" && pwd)/$(basename "$1")"
duration="${2:-620}"
cd "$(dirname "$0")"
source ./env.sh

python3 style.py
python3 sync_images.py
cat engine/scene_head.js engine/scene_data.js engine/scene_body.js > engine/scene.js
node --check engine/scene.js

python3 - "$narration" "$duration" <<'PYTHON'
import json
import sys

import anchors

tokens = [anchors.normalize(word) for word in open(sys.argv[1], encoding="utf8").read().split()]
duration = float(sys.argv[2])
positions, missing = anchors.locate(anchors.load_anchors(), tokens)
if missing:
    sys.exit(f"âncoras não encontradas no texto: {missing}")
times = {name: round(position / len(tokens) * duration, 2) for name, position in positions.items()}
data = {"END": duration, "DUR": duration + 6, "T": times, "BLK": [], "WORDS": [], "PAGES": {}}
with open("engine/data_mock.js", "w", encoding="utf8") as handle:
    handle.write("window.D=" + json.dumps(data) + ";")
print(len(times), "âncoras simuladas")
PYTHON

sed 's#"data.js"#"data_mock.js"#' engine/stage.html > engine/stage_mock.html
sed 's#stage.html#stage_mock.html#g' engine/check.mjs > engine/check_mock.mjs
node engine/check_mock.mjs
