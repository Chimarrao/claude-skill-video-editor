#!/usr/bin/env bash
# uso: sync.sh <pasta animacao do video> <pasta de trabalho do Remotion (com node_modules)>
# Copia o motor (src), plan.json/scenes.json do plan.py e as imagens para a pasta de trabalho. Rode depois de CADA plan.py.
set -euo pipefail
A=$(cd "$1" && pwd); R=$2; HERE=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$R/data" "$R/public/img"
rm -rf "$R/src"; cp -r "$HERE/src" "$R/src"; cp "$HERE/tsconfig.json" "$R/"; cp "$HERE"/scripts/*.mjs "$R/" 2>/dev/null || true
cp "$A/plan.json" "$R/data/plan.json"; cp "$A/src/scenes/scenes.json" "$R/data/scenes.json"
rsync -a --delete "$A/src/images/" "$R/public/img/" 2>/dev/null || { rm -rf "$R/public/img"; cp -r "$A/src/images" "$R/public/img"; }
python3 - "$R" <<'PY'
import os,sys,json
r=sys.argv[1]; d={}
for f in sorted(os.listdir(r+"/public/img")):
    n=os.path.splitext(f)[0]
    if n not in d or f.endswith(".png"): d[n]=f
json.dump(d,open(r+"/data/images.json","w"),indent=0)
print(len(d),"imagens")
PY
# após sync: calcular faixas ativas  ->  cd /tmp/rmproj && npx esbuild src/ranges.ts --bundle --platform=node --format=cjs --outfile=/tmp/rmtmp/ranges.cjs && node /tmp/rmtmp/ranges.cjs > ranges.json
