#!/usr/bin/env bash
# Renderiza um projeto do Kdenlive sem abrir o programa (usa o melt, que vem com ele). Serve só para conferir.
#
# Uso: render_preview.sh projeto.kdenlive saida.mp4 [quadro inicial] [quadro final]
set -euo pipefail

project="${1:?projeto .kdenlive}"
output="${2:?arquivo de saída}"

# No macOS o melt fica dentro do aplicativo
melt="$(command -v melt || true)"
if [ -z "$melt" ] && [ -x "/Applications/kdenlive.app/Contents/MacOS/melt" ]; then
  melt="/Applications/kdenlive.app/Contents/MacOS/melt"
fi
if [ -z "$melt" ]; then
  echo "melt não encontrado: instale o Kdenlive" >&2
  exit 1
fi

range=()
if [ $# -ge 4 ]; then range=("in=$3" "out=$4"); fi
# ${range[@]+...}: o bash 3.2 do macOS falha com lista vazia no modo estrito
# Com o prefixo xml: o melt lê os quadros por segundo do projeto; sem ele, usa 25
"$melt" "xml:$project" ${range[@]+"${range[@]}"} -consumer "avformat:$output" vcodec=libx264 crf=20 preset=veryfast acodec=aac
echo "pronto: $output"
