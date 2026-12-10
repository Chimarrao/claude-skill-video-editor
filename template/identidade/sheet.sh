#!/usr/bin/env bash
# sheet.sh <video> <saida.jpg> t1 t2 ... (contact sheet 3 colunas)
v=$1;o=$2;shift 2;i=0;for t in "$@";do ffmpeg -v error -y -ss $t -i "$v" -frames:v 1 -vf scale=640:360 /tmp/idv/sh_$i.png;i=$((i+1));done
python3 - "$o" $i <<'P'
import sys
from PIL import Image
o,n=sys.argv[1],int(sys.argv[2]);ims=[Image.open(f"/tmp/idv/sh_{k}.png") for k in range(n)];c=3;r=(n+c-1)//c
s=Image.new("RGB",(640*c,360*r));[s.paste(im,((k%c)*640,(k//c)*360)) for k,im in enumerate(ims)];s.save(o,quality=85)
P
