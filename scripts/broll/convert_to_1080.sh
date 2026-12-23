#!/usr/bin/env bash
# Converte B-roll 4K ou 1440p para 1080p com perda mínima. Nunca amplia: abaixo de 1080p, recusa.
#
# Uso: convert_to_1080.sh arquivo.mp4 [...]
# Substitui o arquivo; o original vai para _lixo_original_4k/, ao lado.
set -uo pipefail

failures=0
for file in "$@"; do
  height="$(ffprobe -v error -select_streams v:0 -show_entries stream=height -of csv=p=0 "$file" | tr -dc '0-9')"
  if [ "${height:-0}" -lt 1080 ]; then
    echo "RECUSADO $file: ${height:-?}p, nunca ampliar"
    failures=$((failures + 1))
    continue
  fi
  if [ "$height" -eq 1080 ]; then
    echo "ok $file já é 1080p"
    continue
  fi
  converted="${file%.*}.1080tmp.mp4"
  originals="$(dirname "$file")/_lixo_original_4k"
  # -2: a largura acompanha a proporção da fonte
  if ffmpeg -v error -y -i "$file" -vf "scale=-2:1080:flags=lanczos" -c:v libx264 -crf 14 -preset slow -pix_fmt yuv420p -c:a copy "$converted"; then
    mkdir -p "$originals"
    mv "$file" "$originals/"
    mv "$converted" "$file"
    echo "convertido $file ${height}p -> 1080p"
  else
    echo "FALHOU $file"
    failures=$((failures + 1))
  fi
done
[ "$failures" -eq 0 ]
