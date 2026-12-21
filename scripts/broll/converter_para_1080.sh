#!/bin/bash
# Converte B-roll 4K/1440p para 1080p com perda mínima (lanczos, crf 14). NUNCA amplia: se a altura for < 1080, recusa (regra do canal, 21/12/2026).
# Uso: converter_para_1080.sh arquivo.mp4 [...]   (substitui o arquivo; o original >1080 vai para _lixo_original_4k/ ao lado)
for f in "$@"; do
  h=$(ffprobe -v error -select_streams v:0 -show_entries stream=height -of csv=p=0 "$f")
  if [ "$h" -lt 1080 ]; then echo "RECUSADO $f: ${h}p < 1080p (nunca ampliar)"; continue; fi
  if [ "$h" -eq 1080 ]; then echo "ok $f já é 1080p"; continue; fi
  d=$(dirname "$f"); mkdir -p "$d/_lixo_original_4k"; t="${f%.*}.1080tmp.mp4"
  ffmpeg -v error -y -i "$f" -vf "scale=1920:1080:flags=lanczos" -c:v libx264 -crf 14 -preset slow -pix_fmt yuv420p -c:a copy "$t" && mv "$f" "$d/_lixo_original_4k/" && mv "$t" "$f" && echo "convertido $f ${h}p -> 1080p"
done
