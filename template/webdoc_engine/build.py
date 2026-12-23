#!/usr/bin/env python3
"""build.py (2 passes): P fixos -> data.js(P) -> cena registra IV -> blocos A = união dos intervalos; B-roll (2x) nos vãos -> data.js final + plan.json."""
import json,os,re,subprocess,sys
from anchors import resolve
from blocks import *
import medir_logos   # atualiza engine/logos_medidas.js (gate de logo cortada)
T,miss,W=resolve(); assert not miss,miss
HERE=os.path.dirname(os.path.abspath(__file__))
DUR=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',HERE+'/../pronto.wav']))
END=round(DUR-6.9,2)     # vinheta final do pacote de marca
def tt(x):
    if isinstance(x,(int,float)): return float(x)
    m=re.fullmatch(r'(\w+)([+-][\d.]+)?',x); return T[m.group(1)]+(float(m.group(2)) if m.group(2) else 0)
P=[];PG={}
for a,d,pg,marks in PAGES:
    s=tt(a);P.append({'k':'P','s':round(s,2),'e':round(s+d,2),'page':pg,'marks':[{'i':i,'t':round(tt(t),2)} for i,t in marks]});PG[pg]=json.load(open(HERE+'/pages/'+pg+'.json'))
def write(blk):
    D={'END':END,'DUR':round(DUR,2),'T':T,'BLK':blk,'PAGES':PG,'MAXSHIFT':6}
    open(HERE+'/engine/data.js','w',encoding='utf8').write('window.D='+json.dumps(D,ensure_ascii=False)+';')
env=dict(os.environ)
write(P)
subprocess.check_call(['node','ivdump.mjs'],cwd=HERE+'/engine',env=env)
IV=json.load(open(HERE+'/iv.json'))
for d in IV['drop']: print('  ',d)
# blocos A = união dos intervalos de animação (funde vãos < MIN_F)
iv=sorted((max(0,a),min(END,b)) for a,b,_ in IV['iv'])
A=[]
for a,b in iv:
    if A and a-A[-1][1]<MIN_F: A[-1][1]=max(A[-1][1],b)
    else: A.append([a,b])
# fatias de páginas: A nunca cobre P (fitA já impede); recorta por segurança
def sub(seg,P):
    out=[seg]
    for p in P:
        n=[]
        for s,e in out:
            if p['e']<=s or p['s']>=e: n.append([s,e]);continue
            if s<p['s']: n.append([s,p['s']])
            if e>p['e']: n.append([p['e'],e])
        out=n
    return out
A=[x for s in A for x in sub(s,P)]
blk=[{'k':'A','s':round(a,2),'e':round(b,2)} for a,b in A if b-a>.5]+P
blk.sort(key=lambda b:b['s'])
# vãos -> F
F=[];cur=0.0
for b in blk+[{'s':END,'e':END}]:
    if b['s']-cur>0.05: F.append([cur,b['s']])
    cur=max(cur,b['e'])
# CUTS: separa vãos em pontos de troca de fonte (cada pedaço ≥ MIN_F)
_cuts=sorted(tt(c) for c in CUTS)
F2=[]
for s,e in F:

    cs=[c for c in _cuts if s+MIN_F<=c<=e-MIN_F]
    p=[s]+cs+[e]
    for i in range(len(p)-1): F2.append([p[i],p[i+1]])
F=F2
fb=[]
for s,e in F:
    d=e-s
    if d<MIN_F-.2: fb.append({'k':'G','s':round(s,2),'e':round(e,2)}); continue   # vão pequeno: fica só o A-roll (fundo)
    n=max(1,-(-int(d*100)//int(MAX_F*100)));st=d/n
    for i in range(n): fb.append({'k':'F','s':round(s+i*st,2),'e':round(s+(i+1)*st,2)})
# aloca fontes (sem repetir trecho; continua a partir da dica anterior)
hints=sorted([(tt(a),s,i) for a,s,i in HINTS])
import glob
dur={}
for k,v in SRC.items():
    f=glob.glob(f'{HERE}/../Assets/videos/{v}*')[0]
    dur[k]=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f]))
used={k:[] for k in SRC}
for _k,_v in BAD.items():
    used.setdefault(_k,[]).extend(_v)
def alloc(src,pref,need):
    c=pref
    for _ in range(200):
        bad=[u for u in used[src] if c<u[1]+1 and c+need>u[0]-1]
        if not bad: break
        c=max(u[1] for u in bad)+1
    if c+need>dur[src]-1:
        c=0
        for _ in range(200):
            bad=[u for u in used[src] if c<u[1]+1 and c+need>u[0]-1]
            if not bad: break
            c=max(u[1] for u in bad)+1
    assert c+need<=dur[src]-.5,('sem trecho livre',src)
    used[src].append((c,c+need));return round(c,2)
clips=[]
for b in fb:
    if b['k']!='F': continue
    fx=[f for f in globals().get('FIXED',[]) if abs(f[0]-b['s'])<.6]
    if fx:
        _,fs_,fin,fsp=fx[0]; clips.append({'t':b['s'],'dur':round(b['e']-b['s'],2),'src':fs_,'in':fin,'out':round(fin+(b['e']-b['s'])*fsp,2),'speed':fsp,'fixo':1}); b.update(src=fs_,inn=fin); continue
    h=[x for x in hints if x[0]<=b['s']+.01]; h=h[-1] if h else hints[0]
    SP=SPEED_PEOPLE if h[1] in PEOPLE else SPEED
    need=(b['e']-b['s'])*SP
    pref=h[2]+max(0,(b['s']-h[0]))*SP
    try: ini=alloc(h[1],pref,need)
    except AssertionError:
        for alt in ALT:
            if alt==h[1]: continue
            try: ini=alloc(alt,0,need); h=(h[0],alt,ini); print('ALT',b['s'],h[1],'(fonte curta)'); break
            except AssertionError: pass
        else: raise
    b.update(src=h[1],inn=ini)
    clips.append({'t':b['s'],'dur':round(b['e']-b['s'],2),'src':h[1],'in':ini,'out':round(ini+need,2),'speed':SP})
allb=sorted(blk+[b for b in fb if b['k']=='F'],key=lambda b:b['s'])
write(allb)
# janelas do overlay: cada bloco A/P = 1 janela (partes ≤ 14 s só se precisar)
wins=[]
for b in allb:
    if b['k'] not in 'AP': continue
    d=b['e']-b['s'];n=max(1,-(-int(round(d*100))//1400));st=d/n
    for i in range(n): wins.append({'k':b['k'],'s':round(b['s']+i*st,3),'e':round(b['s']+(i+1)*st,3)})
plan={'dur':round(DUR,2),'end':END,'blocks':allb,'clips':clips,'windows':wins}
json.dump(plan,open(HERE+'/plan.json','w'),indent=1,ensure_ascii=False)
foot=sum(c['dur'] for c in clips)
print(f'blocos A {sum(b["k"]=="A" for b in allb)} · P {len(P)} · B-roll {len(clips)} clipes {foot:.0f}s ({foot/END*100:.0f}%) · janelas {len(wins)}')
big=sorted(((b['e']-b['s'],b['k'],b['s']) for b in allb if b['k']=='A'),reverse=True)[:5]
print('maiores A:',[(round(x,1),round(s,1)) for x,k,s in big])
# gates
bad=0
for b in allb:
    if b['k']=='F':
        for o in allb:
            if o['k'] in 'AP' and o['s']<b['e']-.01 and o['e']>b['s']+.01: print('!! B-roll sobreposto à animação',b,o);bad+=1
if bad: sys.exit(1)
import gate_qualidade_broll as _GQ
_GQ.check(False) or print('!! ATENÇÃO: B-roll fora de 1080p (gate_qualidade_broll.py)')
