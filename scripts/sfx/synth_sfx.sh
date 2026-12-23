#!/usr/bin/env bash
# Gera de novo os sons-base em assets/sfx/. São sintetizados com o ffmpeg, então não têm direitos autorais de terceiros.
#
# Uso: synth_sfx.sh [pasta]
set -euo pipefail

folder="${1:-$(dirname "$0")/../../assets/sfx}"
mkdir -p "$folder"

# Sintetiza um som: nome, fonte, filtros
synth() { ffmpeg -v error -y -f lavfi -i "$2" -af "$3" "$folder/$1.wav"; }

synth whoosh "anoisesrc=d=0.6:c=pink:a=0.7" "highpass=f=300,lowpass=f=6000,afade=t=in:d=0.25,afade=t=out:st=0.25:d=0.35"
synth pop "sine=f=520:d=0.14" "afade=t=out:st=0.02:d=0.12,volume=0.8"
synth tick "sine=f=2200:d=0.05" "afade=t=out:st=0.005:d=0.045"
synth hit "sine=f=70:d=0.5" "afade=t=out:st=0.03:d=0.45,volume=1.5"
