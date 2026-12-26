#!/usr/bin/env bash
# Baixa B-roll do YouTube sempre em 1080p. Retomável: rode de novo até "faltam 0".
#
# Uso: IDS="id1 id2" download_1080.sh <pasta dos vídeos>
# Variáveis: T=150         segundos por download
#            WORK_DIR      pasta provisória (padrão: a temporária do sistema)
# Anota ID, título, canal e duração em fontes.tsv, ao lado da pasta dos vídeos: é de lá que sai o crédito.
# Vídeo que já existe abaixo de 1080p é baixado de novo, e o antigo vai para _lixo_720/.
set -uo pipefail

folder="${1:?pasta de destino dos vídeos}"
mkdir -p "$folder"
folder="$(cd "$folder" && pwd)"
work="${WORK_DIR:-${TMPDIR:-/tmp}/ytdl}"
mkdir -p "$work"
downloader="$(command -v yt-dlp || true)"
if [ -z "$downloader" ] && [ -x "$HOME/.local/bin/yt-dlp" ]; then downloader="$HOME/.local/bin/yt-dlp"; fi
if [ -z "$downloader" ]; then
  echo "yt-dlp não encontrado" >&2
  exit 1
fi

# Altura do vídeo, em pixels; 0 se não der para ler
height_of() {
  local height
  height="$(ffprobe -v error -select_streams v:0 -show_entries stream=height -of csv=p=0 "$1" | tr -dc '0-9')"
  echo "${height:-0}"
}
# Primeiro .mp4 de um id numa pasta, sem os pedaços ainda não juntados (.f137.mp4)
video_of() { find "$1" -maxdepth 1 -name "$2 - *.mp4" ! -name '*.f[0-9]*.mp4' 2>/dev/null | head -1; }
# Limita o tempo quando o comando timeout existe (o macOS não traz)
limited() {
  local seconds="$1"
  shift
  if command -v timeout >/dev/null; then timeout "$seconds" "$@"; else "$@"; fi
}

missing=0
for id in ${IDS:?defina IDS="id1 id2"}; do
  current="$(video_of "$folder" "$id")"
  if [ -n "$current" ] && [ "$(height_of "$current")" -ge 1080 ]; then continue; fi
  limited "${T:-150}" "$downloader" -q --no-warnings -f 'bv*[height<=1080]+ba/b[height<=1080]' -S 'res:1080,fps' \
    --print-to-file "%(id)s	%(title)s	%(channel)s	%(duration_string)s" "$(dirname "$folder")/fontes.tsv" \
    --merge-output-format mp4 -o "$work/%(id)s - %(title).80s.%(ext)s" "https://www.youtube.com/watch?v=$id" 2>&1 | tail -1
  fresh="$(video_of "$work" "$id")"
  if [ -z "$fresh" ]; then
    missing=$((missing + 1))
    continue
  fi
  if [ -n "$current" ]; then
    mkdir -p "$folder/_lixo_720"
    mv "$current" "$folder/_lixo_720/"
  fi
  mv "$fresh" "$folder/"
  height="$(height_of "$folder/$(basename "$fresh")")"
  if [ "$height" -lt 1080 ]; then echo "AVISO $id só existe em ${height}p"; else echo "ok $id ${height}p"; fi
done
echo "faltam $missing"
