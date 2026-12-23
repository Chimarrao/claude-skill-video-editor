#!/usr/bin/env bash
# Encerra o que sobrou de um render: scripts de render, servidor vite e Chrome sem janela.
#
# Uso: kill_render.sh
# Os colchetes nos padrões impedem que o pkill encontre a si mesmo.
set -u

for pattern in "render_slice[s]" "render_on[e]" "render_db[g]" "[Cc]hrom.*--headles[s]" "ffmpeg-installe[r]"; do
  pkill -9 -f "$pattern"
done
# O vite termina bem com o sinal normal
for pattern in "bin/vi[t]e" "npm star[t]"; do
  pkill -f "$pattern"
done
sleep 3
echo "restantes: $(pgrep -f 'render_on[e]|render_slice[s]|bin/vi[t]e' | wc -l | tr -d ' ')"
