#!/usr/bin/env bash
# final2.sh <partes: ex "0 1 2"> -> cena de 58,6 s (A-roll grade+Tux, footage, animações antigas) em /tmp/idv/g<i>.mp4 (10 s cada, paralelo)
# precisa dos frames do footage em /tmp/idv/foot/{a,b,c}_%04d.jpg (ver LEIAME)
export LD_LIBRARY_PATH=$HOME/libs/root/usr/lib/x86_64-linux-gnu NODE_PATH=$HOME/pp/node_modules
export CHROME=$(find $HOME/pp/browsers -name chrome-headless-shell -type f | head -1)
cd "$(dirname "$0")"; mkdir -p /tmp/idv; [ -e node_modules ] || ln -s $HOME/pp/node_modules node_modules
for i in $@; do T1=$((i*10+10)); [ $i = 5 ] && T1=58.6
 ( FINAL=2 MODE=duck EVOUT=/tmp/idv/g_ev$i.json T0=$((i*10)) T1=$T1 node render.mjs A bg /tmp/idv/g$i.mp4 10 >/dev/null 2>&1 ) & done; wait; ls -la /tmp/idv/g?.mp4
