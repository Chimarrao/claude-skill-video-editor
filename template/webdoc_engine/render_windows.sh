#!/usr/bin/env bash
# Renderiza as janelas da animação (ov/wNNN.mov) com dois processos. Retomável: pula as que já existem.
#
# Uso: render_windows.sh [segundos=150]      no fim, mostra quantas janelas estão prontas
set -euo pipefail
cd "$(dirname "$0")"
source ./env.sh

budget="${1:-150}"
workers=2
mkdir -p ov
for worker in $(seq 0 $((workers - 1))); do
  # EST=0: o tempo é controlado por quem chama
  (cd engine && EST=0 node rwin.mjs "$worker" "$workers" "$budget" > "../ov/render_$worker.log" 2>&1) &
done
wait
find ov -maxdepth 1 -name 'w[0-9]*.mov' ! -name '*.tmp.mov' | wc -l | tr -d ' '
