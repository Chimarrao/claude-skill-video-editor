#!/usr/bin/env python3
"""Folha de contato para CONFERIR logos: cada PNG em fundo branco (esq.) e escuro (dir.), com o nome embaixo.
Uso: folha_logos.py saida.png a.png b.png ...   (regra: toda logo nova é conferida nos 2 fundos antes de entrar no banco)"""
import sys
from PIL import Image,ImageDraw
out,fs=sys.argv[1],sys.argv[2:];C=4;T=220;P=10
rows=(len(fs)+C-1)//C;W=C*(2*T+3*P);H=rows*(T+34)+P
sh=Image.new('RGB',(W,H),(128,128,128));d=ImageDraw.Draw(sh)
for i,f in enumerate(fs):
    r,c=divmod(i,C);x=c*(2*T+3*P)+P;y=r*(T+34)+P
    im=Image.open(f).convert('RGBA');im.thumbnail((T,T))
    for k,bg in enumerate([(255,255,255),(14,24,40)]):
        b=Image.new('RGB',(T,T),bg);b.paste(im,((T-im.width)//2,(T-im.height)//2),im);sh.paste(b,(x+k*(T+P),y))
    d.text((x,y+T+4),f.split('/')[-1][:48]+f' {Image.open(f).size[0]}x{Image.open(f).size[1]}',fill=(255,255,0))
sh.save(out)
