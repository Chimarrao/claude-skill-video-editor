#!/usr/bin/env bash
# final.sh <partes: ex "0 1 2"> -> renderiza partes de 10 s da cena de 1 min (v9, duck) em /tmp/idv/fin<i>.mp4 (paralelo)
export LD_LIBRARY_PATH=$HOME/libs/root/usr/lib/x86_64-linux-gnu NODE_PATH=$HOME/pp/node_modules
export CHROME=$(find $HOME/pp/browsers -name chrome-headless-shell -type f | head -1)
cd "$(dirname "$0")"; mkdir -p /tmp/idv; [ -e node_modules ] || ln -s $HOME/pp/node_modules node_modules
for i in $@; do T1=$((i*10+10)); [ $i = 5 ] && T1=60.2
 ( FINAL=1 MODE=duck EVOUT=/tmp/idv/fin_ev$i.json T0=$((i*10)) T1=$T1 node render.mjs A bg /tmp/idv/fin$i.mp4 9 >/dev/null 2>&1 ) & done; wait; ls -la /tmp/idv/fin?.mp4
