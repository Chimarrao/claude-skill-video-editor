#!/usr/bin/env python3
"""Mede cada imagem de engine/assets/logos -> engine/logos_medidas.js: {nome:[raio, cheio, lado_px, é_svg]}
raio  = distância do centro ao pixel opaco mais afastado, em fração de meia largura do quadro (1 = encosta no círculo; >1 = o círculo corta)
cheio = fração opaca do quadro. Usado pela função ph() e pelo gate LOGO CORTADA / LOGO EM BAIXA."""
import json,os,glob,numpy as np
from PIL import Image
A=os.path.dirname(os.path.abspath(__file__));out={};N=200
for f in sorted(glob.glob(A+'/engine/assets/logos/*')):
    n,e=os.path.splitext(os.path.basename(f))
    if e=='.svg': out[n]=[1.42,.5,9999,1];continue
    if e not in('.png','.jpg','.webp'): continue
    m=Image.open(f).convert('RGBA');L=max(m.size);r=N/L;s=m.resize((max(1,round(m.width*r)),max(1,round(m.height*r))),Image.LANCZOS)
    c=np.zeros((N,N));y=(N-s.height)//2;x=(N-s.width)//2;c[y:y+s.height,x:x+s.width]=np.asarray(s)[:,:,3]
    ys,xs=np.nonzero(c>60);R=float(np.hypot(xs+.5-N/2,ys+.5-N/2).max()/(N/2)) if len(xs) else 0
    out[n]=[round(R,3),round(len(xs)/N/N,3),L,0]
open(A+'/engine/logos_medidas.js','w').write('window.LOGOS_MEDIDAS='+json.dumps(out)+';');print('logos medidas:',len(out))
