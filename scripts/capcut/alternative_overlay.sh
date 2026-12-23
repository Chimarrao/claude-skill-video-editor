#!/usr/bin/env bash
# Plano B se o CapCut perder a transparência do ProRes 4444 (fundo preto): converte o overlay para outro formato com alpha.
#
# Uso: alternative_overlay.sh entrada.mov [qtrle|png|webm]
# Ordem sugerida: qtrle (Apple Animation), png (arquivo maior), webm (o CapCut do Mac costuma ignorar a transparência).
set -euo pipefail

input="${1:?arquivo de entrada}"
format="${2:-qtrle}"
base="${input%.*}"
case "$format" in
  qtrle) output="${base}_qtrle.mov" codec=(-c:v qtrle -pix_fmt argb) ;;
  png) output="${base}_png.mov" codec=(-c:v png -pix_fmt rgba) ;;
  webm) output="${base}.webm" codec=(-c:v libvpx-vp9 -pix_fmt yuva420p -b:v 12M) ;;
  *)
    echo "formato desconhecido: $format (use qtrle, png ou webm)" >&2
    exit 2
    ;;
esac
ffmpeg -v error -y -i "$input" -vf scale=1920:1080 "${codec[@]}" "$output"
echo "$output"
