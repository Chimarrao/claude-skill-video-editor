#!/bin/bash
export LD_LIBRARY_PATH=$HOME/libs/root/usr/lib/x86_64-linux-gnu NODE_PATH=$HOME/pp/node_modules
export CHROME=$(find $HOME/pp/browsers -name chrome-headless-shell -type f | head -1) EST=0
cd "$(dirname "$0")/engine"
for w in 0 1; do node rwin.mjs $w 2 ${1:-150} > /tmp/win_$w.log 2>&1 & done
wait
ls ../ov/w*.mov 2>/dev/null | grep -vc tmp
