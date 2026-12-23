#!/usr/bin/env bash
# Renderiza o overlay do Motion Canvas em trechos: se o Chrome cair por falta de memória, perde-se um trecho, e não tudo.
#
# Uso, em animacao/: render_slices.sh <duração total em segundos> [segundos por trecho=174]
# Variáveis: RES_SCALE=1     força 1080p (o editor volta sozinho para 2, que é 4K)
#            PUPPETEER_DIR   pasta com o puppeteer-core (padrão: /tmp/pp)
#            SLICES_DIR      onde ficam os trechos (padrão: /tmp/slices)
# Trechos prontos são pulados e cada trecho tem 3 tentativas. No fim, junta sem recodificar em output/project.mov.
set -u

here="$(cd "$(dirname "$0")" && pwd)"
total="${1:?informe a duração total do áudio em segundos (plan.json: duration)}"
length="${2:-174}"
puppeteer="${PUPPETEER_DIR:-/tmp/pp}"
slices="${SLICES_DIR:-/tmp/slices}"
server="http://localhost:9000"
mkdir -p "$slices" "$puppeteer"

# Conta com decimais: o bash só faz inteiros
calculate() { python3 -c "import math; print($1)"; }
count="$(calculate "math.ceil($total / $length)")"

# Módulos ES procuram o puppeteer-core a partir da própria pasta: roda uma cópia ao lado dele
if [ ! -d "$puppeteer/node_modules/puppeteer-core" ]; then (cd "$puppeteer" && npm i puppeteer-core >/dev/null 2>&1); fi
cp "$here/render_one.mjs" "$puppeteer/render_one.mjs"

# Define o intervalo que o editor vai renderizar; "null" no fim significa até o final
set_range() {
  python3 - "$1" "$2" <<'PY'
import json
import os
import sys

with open("src/project.meta", encoding="utf8") as file:
    meta = json.load(file)
meta["shared"]["range"] = [float(sys.argv[1]), None if sys.argv[2] == "null" else float(sys.argv[2])]
if os.environ.get("RES_SCALE"):
    meta["rendering"]["resolutionScale"] = float(os.environ["RES_SCALE"])
with open("src/project.meta", "w", encoding="utf8") as file:
    json.dump(meta, file, indent=2)
PY
}

# O editor trunca o scene1.meta quando um render termina ou cai, e o render seguinte sai embaralhado.
# Refaz o arquivo com o plan.py e só continua se ele estiver completo.
restore_meta() {
  if ! python3 plan.py >/dev/null 2>&1; then
    echo "plan.py falhou" >&2
    return 1
  fi
  python3 - <<'PY'
import json
import sys

with open("src/scenes/scene1.meta", encoding="utf8") as file:
    found = len(json.load(file)["timeEvents"])
with open("plan.json", encoding="utf8") as file:
    expected = len(json.load(file)["events"])
if found < expected:
    sys.exit(f"meta truncado ({found} de {expected} eventos): abortando")
PY
}

server_is_up() { curl -s -o /dev/null "$server"; }

# Arquivo reescrito com o vite no ar deixa o editor com estado velho (render vazio ou embaralhado): reinicia antes de cada trecho
restart_server() {
  pkill -f "bin/vi[t]e" 2>/dev/null
  pkill -f "npm star[t]" 2>/dev/null
  # Espera o servidor antigo sair; senão o teste abaixo encontraria ele
  for _ in $(seq 1 20); do
    server_is_up || break
    sleep 1
  done
  rm -rf node_modules/.vite
  (nohup npm start >"$slices/vite.log" 2>&1 &)
  for _ in $(seq 1 40); do
    server_is_up && break
    sleep 1
  done
  sleep 8
}

# Renderiza um trecho: número, início, fim, duração mínima aceitável
render_slice() {
  local slice="$1" start="$2" end="$3" minimum="$4" duration
  rm -f output/project.mov
  pkill -f "[Cc]hrom.*--headles[s]" 2>/dev/null
  sleep 2
  restore_meta || exit 1
  set_range "$start" "$end"
  restart_server
  OUT="$PWD/output" node "$puppeteer/render_one.mjs" 2>&1 | tail -3
  duration="$(ffprobe -v error -show_entries format=duration -of csv=p=0 output/project.mov 2>/dev/null)"
  if [ -n "$duration" ] && [ "$(calculate "int($duration > $minimum)")" = 1 ]; then
    mv output/project.mov "$slices/part_$slice.mov"
    touch "$slices/part_$slice.ok"
    return 0
  fi
  return 1
}

last=$((count - 1))
for slice in $(seq 0 "$last"); do
  if [ -f "$slices/part_$slice.ok" ]; then continue; fi
  start=$((slice * length))
  if [ "$slice" -eq "$last" ]; then
    end=null
    minimum=5
  else
    # O fim do intervalo é inclusivo: termina um quadro antes do próximo trecho
    end="$(calculate "round(($slice + 1) * $length - 1 / 30, 4)")"
    minimum=$((length - 2))
  fi
  for attempt in 1 2 3; do
    echo "== trecho $slice ($start a $end) tentativa $attempt $(date +%T)"
    render_slice "$slice" "$start" "$end" "$minimum" && break
  done
  if [ ! -f "$slices/part_$slice.ok" ]; then
    echo "trecho $slice falhou nas 3 tentativas" >&2
    exit 1
  fi
done
set_range 0 null

# Cada trecho, menos o último, traz um quadro a mais; o outpoint descarta esse quadro (no ProRes o corte é exato)
for slice in $(seq 0 "$last"); do
  echo "file '$slices/part_$slice.mov'"
  if [ "$slice" -lt "$last" ]; then echo "outpoint $length"; fi
done > "$slices/list.txt"
ffmpeg -v error -y -f concat -safe 0 -i "$slices/list.txt" -c copy output/project.mov || exit 1
frames="$(ffprobe -v error -select_streams v:0 -count_packets -show_entries stream=nb_read_packets -of csv=p=0 output/project.mov)"
echo "pronto: $frames quadros (esperado: cerca de $(calculate "round($total * 30) + 1"))"
