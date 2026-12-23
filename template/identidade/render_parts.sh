#!/usr/bin/env bash
# Renderiza a cena de fundo em partes de 10 s, em paralelo, e junta tudo num vídeo.
#
# Uso: render_parts.sh <versão> <modo: full|calm|duck> [segundos=30] [saída.mp4]
# Variáveis: FINAL=1|2 usa uma das cenas completas em vez da demonstração. A cena 2 precisa dos quadros de footage em
#            <temporária>/idv/foot/{a,b,c}_%04d.jpg
set -euo pipefail
cd "$(dirname "$0")"
source ./env.sh

version="${1:?versão}"
mode="${2:?modo}"
seconds="${3:-30}"
output="${4:-videos/bgdemo_v${version}_${mode}.mp4}"
prefix="$work_dir/part_v${version}_${mode}"
if [ -n "${FINAL:-}" ]; then export FINAL; else export DEMO=1; fi

jobs=()
: > "$prefix.txt"
for ((start = 0; start < seconds; start += 10)); do
  end=$((start + 10 < seconds ? start + 10 : seconds))
  part="${prefix}_$start.mp4"
  MODE="$mode" EVOUT="${prefix}_$start.json" T0="$start" T1="$end" node render.mjs A bg "$part" "$version" >"${prefix}_$start.log" 2>&1 &
  jobs+=($!)
  echo "file '$part'" >> "$prefix.txt"
done
for job in "${jobs[@]}"; do
  wait "$job" || { echo "uma das partes falhou: veja ${prefix}_*.log" >&2 && exit 1; }
done
ffmpeg -y -v error -f concat -safe 0 -i "$prefix.txt" -c copy "$output"
echo "ok $output"
