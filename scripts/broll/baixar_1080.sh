#!/bin/bash
# Baixa B-roll do YouTube SEMPRE em 1080p (regra do canal, 21/12/2026): nunca 720p ou menos, salvo exceção declarada.
# Uso: IDS="id1 id2" ./baixar_1080.sh <pasta_videos>      (retomável: rode de novo até "faltam 0"; ~170 s por chamada no VM)
# - baixa em /tmp/ytdl (o VM não apaga fragmentos na pasta do Mac) e move o mp4 pronto
# - seleção: melhor stream com altura <= 1080 (-S res:1080). Se vier 4K/1440p (não deveria), converte para 1080 com lanczos (crf 14)
# - confere a altura final e AVISA se < 1080 (o gate gate_qualidade_broll.py reprova depois)
DEST="${1:?pasta de destino dos vídeos}"; W=/tmp/ytdl; mkdir -p "$W" "$DEST"; cd "$W"; Y=$HOME/.local/bin/yt-dlp
miss=0
for id in $IDS; do
  f=$(ls "$DEST/$id - "*.mp4 2>/dev/null | head -1)
  if [ -n "$f" ]; then h=$(ffprobe -v error -select_streams v:0 -show_entries stream=height -of csv=p=0 "$f"); [ "${h:-0}" -ge 1080 ] && continue; fi
  timeout ${T:-150} $Y -q --no-warnings -f 'bv*[height<=1080]+ba/b[height<=1080]' -S 'res:1080,fps' --merge-output-format mp4 -o '%(id)s - %(title).80s.%(ext)s' "https://www.youtube.com/watch?v=$id" 2>&1 | grep -v Deprec | tail -1
  g=$(ls "$W/$id - "*.mp4 2>/dev/null | grep -v '\.f[0-9]' | head -1)
  if [ -n "$g" ]; then
    h=$(ffprobe -v error -select_streams v:0 -show_entries stream=height -of csv=p=0 "$g")
    if [ "${h:-0}" -gt 1080 ]; then ffmpeg -v error -y -i "$g" -vf scale=1920:1080:flags=lanczos -c:v libx264 -crf 14 -preset veryfast -c:a copy "${g%.mp4}.1080.mp4" && mv "${g%.mp4}.1080.mp4" "$g"; fi
    [ -n "$f" ] && mkdir -p "$DEST/_lixo_720" && mv "$f" "$DEST/_lixo_720/"
    mv "$g" "$DEST/"; echo "ok $id ${h}p"
  else miss=$((miss+1)); fi
done
echo "faltam $miss"; df -h /tmp | tail -1
