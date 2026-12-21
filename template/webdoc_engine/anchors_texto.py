#!/usr/bin/env python3
"""PRÉ-EDIÇÃO sem áudio: confere se cada âncora de anchors.txt existe, NA ORDEM, no texto da narração (.txt) e mostra a posição estimada (%).
Uso: python3 anchors_texto.py "<narracao.txt>"      (sai com 1 se alguma âncora não for achada; ao chegar o áudio, anchors.py resolve os tempos reais)"""
import sys,re,unicodedata
def norm(s):
    s=unicodedata.normalize('NFD',s.lower());s=''.join(c for c in s if unicodedata.category(c)!='Mn');return re.sub(r'[^a-z0-9]','',s)
txt=open(sys.argv[1],encoding='utf8').read();W=txt.split();toks=[norm(w) for w in W]
A=[l.split('=',1) for l in open('anchors.txt',encoding='utf8').read().splitlines() if l.strip() and not l.startswith('#')]
pos=0;bad=[]
for n,ph in A:
    pt=[p for p in (norm(x) for x in ph.split()) if p];f=None
    for i in range(pos,len(toks)-len(pt)+1):
        if toks[i:i+len(pt)]==pt:f=i;break
    if f is None:bad.append((n,ph));continue
    pos=f;print(f'{n:14s} {100*f/len(toks):5.1f}%  {ph}')
print('FALTAM/FORA DE ORDEM:',bad);sys.exit(1 if bad else 0)
