#!/usr/bin/env bash
# uso: ./run.sh <style> <scene>   -> videos/<scene>_<style>.mp4
export LD_LIBRARY_PATH=$HOME/libs/root/usr/lib/x86_64-linux-gnu NODE_PATH=$HOME/pp/node_modules
export CHROME=$(find $HOME/pp/browsers -name chrome-headless-shell -type f | head -1)
cd "$(dirname "$0")"; mkdir -p videos
# ESM não usa NODE_PATH: link local
[ -e node_modules ] || ln -s $HOME/pp/node_modules node_modules
if [ -n "$3" ]; then node render.mjs "$1" "$2" "videos/$2_$1_v$3.mp4" "$3"; else node render.mjs "$1" "$2" "videos/$2_$1.mp4"; fi
