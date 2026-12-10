#!/usr/bin/env bash
# Regera os sons-base em assets/sfx/ (síntese pura com ffmpeg, sem direitos autorais)
d="$(dirname "$0")/../../assets/sfx"; mkdir -p "$d"; cd "$d"
ffmpeg -v error -y -f lavfi -i "anoisesrc=d=0.6:c=pink:a=0.7" -af "highpass=f=300,lowpass=f=6000,afade=t=in:d=0.25,afade=t=out:st=0.25:d=0.35" whoosh.wav
ffmpeg -v error -y -f lavfi -i "sine=f=520:d=0.14" -af "afade=t=out:st=0.02:d=0.12,volume=0.8" pop.wav
ffmpeg -v error -y -f lavfi -i "sine=f=2200:d=0.05" -af "afade=t=out:st=0.005:d=0.045" tick.wav
ffmpeg -v error -y -f lavfi -i "sine=f=70:d=0.5" -af "afade=t=out:st=0.03:d=0.45,volume=1.5" hit.wav
