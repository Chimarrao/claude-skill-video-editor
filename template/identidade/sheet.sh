#!/usr/bin/env bash
# Folha de contato de um vídeo nos instantes dados.
#
# Uso: sheet.sh <video> <saida.jpg> <segundos> [<segundos> ...]
set -euo pipefail

video="${1:?vídeo}"
output="${2:?saída}"
shift 2
ranges=()
# Um trecho de 1 s por instante, com 1 quadro cada
for seconds in "$@"; do ranges+=("$seconds:$(awk "BEGIN { print $seconds + 0.5 }")"); done
python3 "$(dirname "$0")/../../scripts/quality/range_sheet.py" "$video" "$output" "${ranges[@]}" --cols 3
