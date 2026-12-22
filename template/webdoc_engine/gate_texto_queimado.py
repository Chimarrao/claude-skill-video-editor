#!/usr/bin/env python3
"""GATE (revisao: trechos aprovados a olho vao em ocr_ok.json; reprovados em bad_auto.json via --aplicar)
GATE texto queimado de terceiros: amostra cada clipe do plano.json (a cada STEP s da fonte) e roda OCR (tesseract).
Falha se achar palavra GRANDE (altura >= 6% do quadro, conf>=55) = banner/legenda de outro YouTuber (UI do sistema tem fonte pequena).
Uso: python3 gate_texto_queimado.py [orcamento_s=150]  (retomavel: cache em /tmp/ocrgate.json)"""
import json,glob,os,subprocess,sys,time,csv,io
from blocks import SRC
H=os.path.abspath(os.path.dirname(os.path.abspath(__file__))+'/../Assets/videos'); STEP=1.5; MINH=0.045
budget=float([a for a in sys.argv[1:] if not a.startswith('--')][0]) if [a for a in sys.argv[1:] if not a.startswith('--')] else 150; t0=time.time()
C=json.load(open('/tmp/ocrgate.json')) if os.path.exists('/tmp/ocrgate.json') else {}
P=json.load(open('plan.json')); bad=[]; left=0
OK=json.load(open('ocr_ok.json'))['ok'] if os.path.exists('ocr_ok.json') else {}
isok=lambda s,t:any(a<=t<=b for a,b in OK.get(s,[]))
for i,c in enumerate(P['clips']):
    f=glob.glob(f"{H}/{SRC[c['src']]}*")[0]; t=c['in']
    while t<c['out']:
        k=f"{c['src']}@{t:.1f}"
        if k not in C:
            if time.time()-t0>budget: left+=1; t+=STEP; continue
            subprocess.run(['ffmpeg','-v','error','-y','-ss',f'{t:.2f}','-i',f,'-frames:v','1','-vf','scale=1280:-2','/tmp/ocr.png'])
            r=subprocess.run(['tesseract','/tmp/ocr.png','-','--psm','11','tsv'],capture_output=True,text=True).stdout
            big=[]
            for row in csv.DictReader(io.StringIO(r),delimiter='\t',quoting=csv.QUOTE_NONE):
                try:
                    w=row['text'].strip()
                    if w and float(row['conf'])>=55 and len(w)>=3 and sum(ch.isalpha() for ch in w)>=3: big.append((w,int(row['height']),int(row['width'])))
                except: pass
            C[k]=big
        g=[x[0] for x in C.get(k,[]) if len(x)>2 and x[1]>=MINH*720 and x[2]>=1.3*x[1]]
        if g and not isok(c['src'],t): bad.append((i+1,c['src'],round(t,1),g[:6]))
        t+=STEP
json.dump(C,open('/tmp/ocrgate.json','w'))
print('GATE TEXTO QUEIMADO:','faltam',left,'amostras' if left else '', 'FALHAS',len(bad))
for b in bad: print('  clipe g%02d fonte %s t=%.1fs: %s'%b)
if '--aplicar' in sys.argv and bad:
    f='bad_auto.json'; A=json.load(open(f)) if os.path.exists(f) else {}
    for _,src,t,_w in bad: A.setdefault(src,[]).append([round(t-1.6,1),round(t+1.6,1)])
    json.dump(A,open(f,'w')); print('bad_auto.json atualizado: rode build.py de novo')
sys.exit(1 if bad or left else 0)
