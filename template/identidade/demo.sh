#!/usr/bin/env bash
# demo.sh <v> <modo: full|calm|duck>  -> videos/bgdemo_v<v>_<modo>.mp4 (30 s, em 3 partes paralelas, sem áudio)
export LD_LIBRARY_PATH=$HOME/libs/root/usr/lib/x86_64-linux-gnu NODE_PATH=$HOME/pp/node_modules
export CHROME=$(find $HOME/pp/browsers -name chrome-headless-shell -type f | head -1)
cd "$(dirname "$0")"; mkdir -p videos /tmp/idv; [ -e node_modules ] || ln -s $HOME/pp/node_modules node_modules
V=$1; M=$2; O=videos/bgdemo_v${V}_${M}.mp4
for i in 0 1 2; do ( DEMO=1 MODE=$M T0=$((i*10)) T1=$((i*10+10)) node render.mjs A bg /tmp/idv/p${V}${M}$i.mp4 $V >/dev/null 2>&1 ) & done; wait
printf "file '/tmp/idv/p${V}${M}0.mp4'\nfile '/tmp/idv/p${V}${M}1.mp4'\nfile '/tmp/idv/p${V}${M}2.mp4'\n" > /tmp/idv/l${V}${M}.txt
ffmpeg -y -v error -f concat -safe 0 -i /tmp/idv/l${V}${M}.txt -c copy $O && echo ok $O
