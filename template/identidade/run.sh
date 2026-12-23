#!/usr/bin/env bash
# Renderiza uma cena de amostra da identidade visual.
#
# Uso: run.sh <estilo> <cena> [versão]     -> videos/<cena>_<estilo>[_v<versão>].mp4
set -euo pipefail
cd "$(dirname "$0")"
source ./env.sh

style="${1:?estilo}"
scene="${2:?cena}"
version="${3:-}"
output="videos/${scene}_${style}${version:+_v$version}.mp4"
node render.mjs "$style" "$scene" "$output" ${version:+"$version"}
