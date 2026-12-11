#!/usr/bin/env python3
"""build.py -> engine/data.js (D.BLK/T/PAGES) + plan.json (clips 2x, janelas do overlay, cobertura, gates de plano)."""
import json,os,re,sys,subprocess
from anchors import resolve
from blocks import PLAN,SRC,SPEED
T,miss,W=resolve(); assert not miss,miss
DUR=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0','../pronto.wav']))
FINAL_AT=DUR-6.9          # a vinheta final do pacote de marca entra aqui (final_before_end=6.9)
def tt(x):
    if isinstance(x,(int,float)): return float(x)
    m=re.fullmatch(r'(\w+)([+-][\d.]+)?',x); return T[m.group(1)]+(float(m.group(2)) if m.group(2) else 0)
blk=[]
for i,b in enumerate(PLAN):
    s=tt(b[1]); blk.append({'k':b[0],'s':round(s,2),'raw':b})
for i,b in enumerate(blk):
    b['e']=round(blk[i+1]['s'] if i+1<len(blk) else FINAL_AT,2)
PAGES={}
for b in blk:
    r=b.pop('raw')
    if b['k']=='F': b.update(src=r[2],inn=r[3],pill=r[4])
    if b['k']=='P':
        b['page']=r[2];b['marks']=[{'i':i,'t':round(tt(t),2)} for i,t in r[3]]
        PAGES[r[2]]=json.load(open('pages/'+r[2]+'.json'))
D={'END':round(FINAL_AT,2),'DUR':round(DUR,2),'T':T,'BLK':blk,'PAGES':PAGES,'MAXSHIFT':6}
open('engine/data.js','w',encoding='utf8').write('window.D='+json.dumps(D,ensure_ascii=False)+';')
# clips (2x) + janelas
clips=[];wins=[];used={}
for b in blk:
    if b['k']=='F':
        d=b['e']-b['s'];n=d*SPEED
        clips.append({'t':b['s'],'dur':round(d,2),'src':b['src'],'in':b['inn'],'out':round(b['inn']+n,2),'speed':SPEED,'pill':b['pill']})
        used.setdefault(b['src'],[]).append((b['inn'],b['inn']+n,b['s']))
        if b['pill'] or b['s'] in (T['a_itc'],T['a_wccf']): wins.append((b['s'],b['e'],'F'))
    else: wins.append((b['s'],b['e'],b['k']))
# funde janelas adjacentes e divide em partes de <=10 s
m=[]
for s,e,k in wins:
    if m and abs(m[-1][1]-s)<.02: m[-1]=(m[-1][0],e)
    else: m.append((s,e))
parts=[]
for s,e in m:
    n=max(1,-(-int(round((e-s)*100))//1000)); step=(e-s)/n
    for j in range(n): parts.append((round(s+j*step,3),round(s+(j+1)*step,3)))
plan={'dur':D['DUR'],'end':D['END'],'blocks':blk,'clips':clips,'windows':[{'s':a,'e':b} for a,b in parts]}
json.dump(plan,open('plan.json','w'),indent=1,ensure_ascii=False)
# relatório
foot=sum(c['dur'] for c in clips)
print(f'blocos {len(blk)} · B-roll {foot:.0f}s de {FINAL_AT:.0f}s = {foot/FINAL_AT*100:.0f}% · janelas de overlay {len(parts)} ({sum(b-a for a,b in parts):.0f}s)')
for k in SRC: 
    r=sorted((a,b,t) for a,b,t in used.get(k,[]))
    for (a,b,_),(c,d,_) in zip(r,r[1:]):
        if c<b: print('!! REPETE trecho da fonte',k,(a,b),(c,d))
print('maior bloco:',max((b['e']-b['s'],b['k'],b['s']) for b in blk))
