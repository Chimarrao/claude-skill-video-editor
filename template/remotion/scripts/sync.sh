#!/usr/bin/env bash
# Copia o motor, o plano e as imagens de um vídeo para a pasta de trabalho do Remotion. Rode depois de cada plan.py.
#
# Uso: sync.sh <pasta animacao do vídeo> <pasta de trabalho, com node_modules>
# Depois, calcule as faixas ativas na pasta de trabalho:
#   npx esbuild src/ranges.ts --bundle --platform=node --format=cjs --outfile=/tmp/ranges.cjs && node /tmp/ranges.cjs > ranges.json
set -euo pipefail

project="$(cd "${1:?pasta animacao}" && pwd)"
work="${2:?pasta de trabalho}"
engine="$(cd "$(dirname "$0")/.." && pwd)"

mkdir -p "$work/data" "$work/public"
work="$(cd "$work" && pwd)"
rm -rf "${work:?}/src" "${work:?}/public/img"
cp -R "$engine/src" "$work/src"
cp "$engine/tsconfig.json" "$engine"/scripts/*.mjs "$work/"
cp "$project/plan.json" "$work/data/plan.json"
cp "$project/src/scenes/scenes.json" "$work/data/scenes.json"
cp -R "$project/src/images" "$work/public/img"

# Índice nome -> arquivo; havendo dois formatos, vale o PNG
python3 - "$work" <<'PY'
import json
import sys
from pathlib import Path

work = Path(sys.argv[1])
index = {}
for path in sorted((work / "public/img").iterdir()):
    if path.stem not in index or path.suffix == ".png":
        index[path.stem] = path.name
(work / "data/images.json").write_text(json.dumps(index, indent=0), encoding="utf8")
print(len(index), "imagens")
PY
