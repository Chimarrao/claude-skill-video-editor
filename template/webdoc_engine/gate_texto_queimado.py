#!/usr/bin/env python3
"""GATE TEXTO QUEIMADO (v2, 22/12/2026) — nenhum texto/selo de outro YouTuber pode ir para o rascunho.
Duas travas, as DUAS obrigatórias (o mkspec.py chama `checar()` e não gera o spec sem elas):
 1) AUTOMÁTICA: cada clipe do plan.json, 2 quadros por segundo (quadro repetido é pulado), com 5 regras:
      GRANDE   palavra com altura >= 4,5% do quadro (banner/título)
      LEGENDA  linha centralizada na metade de baixo, altura >= 2,4% (legenda; foi o que vazou no ExplainingComputers)
      SELO     bloco chapado amarelo/laranja/vermelho/magenta com desenho/texto dentro (pílula, >>>, "subscribe")
      RABISCO  traço vermelho feito à mão (sublinhado, seta, círculo)
      PALAVRA  subscribe, inscreva-se, patreon, sponsor... em qualquer tamanho legível
    OCR em 2 passes (cinza e invertido). Suspeita BLOQUEIA: ou o trecho sai (--aplicar) ou é liberado a olho (ocr_ok.json).
 2) VISUAL: `--folha` gera sheets/revisao_N.jpg; quem edita OLHA todas e registra com `--aprovar`. O OCR não é infalível.
    A aprovação vale só para aquele trecho exato (vídeo+início+fim): mudou o clipe, revisa de novo.
Uso: gate_texto_queimado.py [orçamento_s=150]   roda/retoma a parte automática
     ... --varrer D [orç]     ANTES de escolher trechos: varre a fonte inteira e marca tudo que tem texto queimado
     ... --aplicar            manda as falhas para bad_auto.json (depois: build.py de novo)
     ... --folha              gera as folhas de revisão
     ... --aprovar todos | 1,2,5   registra os clipes OLHADOS e limpos em revisao_broll.json
Cache em ocr_cache.json, por ID do vídeo (o antigo ficava em /tmp pela LETRA da fonte e misturava projetos)."""
import json,glob,os,subprocess,sys,time,csv,io,re
from concurrent.futures import ThreadPoolExecutor
AQUI=os.path.dirname(os.path.abspath(__file__));V='v2.5'
VID=os.path.abspath(AQUI+'/../Assets/videos');CACHE=AQUI+'/ocr_cache.json';REV=AQUI+'/revisao_broll.json'
W,H=1280,720;FPS=2
PALAVRAS=re.compile(r'^(subscribe|subscribed|inscreva|inscreva-se|inscrev[ae]r?|patreon|sponsor|sponsored|patrocinad\w*|suscr[ií]bete|abonnieren)$',re.I)
def jl(f,d):
    return json.load(open(f)) if os.path.exists(f) else d
def fonte(vid):
    g=[x for x in glob.glob(VID+'/*') if os.path.basename(x).startswith(vid) and x.endswith(('.mp4','.mkv','.webm','.mov'))]
    assert g,'fonte não encontrada em Assets/videos: '+vid
    return g[0]
def quadros(f,a,b,fps=FPS):
    """gera (t,quadro BGR 1280x720), sempre incluindo o início e o fim do trecho"""
    import numpy as np
    p=subprocess.Popen(['ffmpeg','-v','error','-ss',f'{a:.3f}','-t',f'{max(b-a,.1):.3f}','-i',f,'-vf',f'fps={fps}:start_time=0:round=near,scale={W}:{H}','-f','rawvideo','-pix_fmt','bgr24','-'],stdout=subprocess.PIPE)
    n=0
    while True:
        r=p.stdout.read(W*H*3)
        if len(r)<W*H*3: break
        yield round(a+n/fps,2),np.frombuffer(r,np.uint8).reshape(H,W,3); n+=1
    p.wait()
    if n==0: raise SystemExit(f'GATE TEXTO QUEIMADO: não consegui ler {os.path.basename(f)} em {a:.1f}s (falha = bloqueia)')
def igual(a,b):
    """mesmo quadro? compara por blocos de 40 px, para uma legenda pequena não se perder na média"""
    import cv2
    d=cv2.resize(cv2.absdiff(a,b),(32,18),interpolation=cv2.INTER_AREA); return d.max()<4
def ocr(img):
    import cv2
    ok,buf=cv2.imencode('.bmp',img)
    r=subprocess.run(['tesseract','stdin','-','--psm','11','tsv'],input=buf.tobytes(),capture_output=True,env={**os.environ,'OMP_THREAD_LIMIT':'1'})
    if r.returncode: raise SystemExit('tesseract falhou: '+r.stderr.decode()[:200])
    out=[]
    for row in csv.DictReader(io.StringIO(r.stdout.decode('utf8','ignore')),delimiter='\t',quoting=csv.QUOTE_NONE):
        try:
            w=(row['text'] or '').strip();c=float(row['conf'])
            if w and c>=45: out.append((w,int(row['left']),int(row['top']),int(row['width']),int(row['height']),c))
        except (ValueError,TypeError,KeyError): pass
    return out
def linhas(ws):
    """junta palavras da mesma altura/linha"""
    L=[]
    for w in sorted(ws,key=lambda w:(w[2]+w[4]/2,w[1])):
        for l in L:
            cy=sum(x[2]+x[4]/2 for x in l)/len(l);h=max(x[4] for x in l)
            if abs(w[2]+w[4]/2-cy)<.5*h and .5<w[4]/h<2: l.append(w);break
        else: L.append([w])
    out=[]
    for l in L:
        l.sort(key=lambda w:w[1]);cur=[l[0]]
        for w in l[1:]:
            if w[1]-(cur[-1][1]+cur[-1][3])>2.2*max(w[4],cur[-1][4]): out.append(cur);cur=[w]
            else: cur.append(w)
        out.append(cur)
    return out
def selos(q):
    import cv2,numpy as np
    hsv=cv2.cvtColor(q,cv2.COLOR_BGR2HSV);h,s,v=cv2.split(hsv);out=[]
    forte=(s>165)&(v>150)
    for nome,m in (('amarelo/laranja',(h>=14)&(h<=36)),('vermelho',(h<=6)|(h>=173)),('magenta',(h>=145)&(h<173))):
        k=(m&forte).astype(np.uint8)*255
        k=cv2.morphologyEx(k,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8))
        for c in cv2.findContours(k,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
            x,y,w,hh=cv2.boundingRect(c);a=cv2.contourArea(c)
            if not(.0025*W*H<=a<=.25*W*H) or hh<26 or w<1.25*hh or a<.72*w*hh: continue
            r=q[y+3:y+hh-3,x+6:x+w-6];g=cv2.cvtColor(r,cv2.COLOR_BGR2GRAY)
            if g.size==0: continue
            med=np.median(g);cont=(cv2.absdiff(g,np.full_like(g,int(med)))>70).mean()
            if .05<cont<.6: out.append((nome,x,y,w,hh))
    return out
def rabiscos(q):
    """risco feito à mão em vermelho (sublinhado, seta, círculo): traço contínuo, largo e fino. Letra vermelha é solta e estreita, não entra."""
    import cv2,numpy as np
    h,s,v=cv2.split(cv2.cvtColor(q,cv2.COLOR_BGR2HSV));k=(((h<=9)|(h>=170))&(s>140)&(v>120)).astype(np.uint8)
    n,lab,st,_=cv2.connectedComponentsWithStats(k,connectivity=8);out=[]
    for i in range(1,n):
        x,y,w,hh,a=(int(z) for z in st[i])
        if not(w>=.03*W and 4<=hh<=.35*H and a>=110): continue
        m=(lab[y:y+hh,x:x+w]==i).astype(np.uint8);esp=2*float(cv2.distanceTransform(cv2.copyMakeBorder(m,1,1,1,1,cv2.BORDER_CONSTANT),cv2.DIST_L2,3).max())
        fino=esp<=13 and (hh<=14 or a<=.75*w*hh);seta=a>=700 and .4<a/(w*hh)<.72        # traço de caneta, ou seta cheia; ícone e botão enchem o quadro
        if not(fino or seta): continue
        Y0,Y1,X0,X1=max(0,y-14),min(H,y+hh+14),max(0,x-14),min(W,x+w+14);fora=lab[Y0:Y1,X0:X1]!=i;viz=q[Y0:Y1,X0:X1][fora].astype(int)
        cor=np.median(viz.max(1)-viz.min(1));luz=viz.max(1)                                 # em volta: tela lisa e sem cor (terminal, página)
        if cor<25 and luz.std()<(90 if fino else 66) and (fino or np.median(luz)<40): out.append((x,y,w,hh))
    return out
def analisar(q):
    import cv2
    g=cv2.cvtColor(q,cv2.COLOR_BGR2GRAY);ach=[]
    for img in (g,255-g):
        ws=ocr(img)
        for w,x,y,ww,h,c in ws:
            let=sum(ch.isalpha() for ch in w)
            if let>=3 and c>=(55 if let>=5 else 80) and h>=.045*H and ww>=1.3*h: ach.append('GRANDE '+w)   # ícone lido como 'EAS'/'Boa' fica < 77; texto curto real, > 80
            if h>=.018*H and PALAVRAS.match(w.strip('.,!:;')): ach.append('PALAVRA '+w)
        for l in linhas([w for w in ws if w[4]>=.024*H and w[4]<=.2*H]):
            x0=l[0][1];x1=max(w[1]+w[3] for w in l);cy=sum(w[2]+w[4]/2 for w in l)/len(l);tx=' '.join(w[0] for w in l)
            if cy>.5*H and abs((x0+x1)/2-W/2)<.06*W and x1-x0>.14*W and sum(ch.isalpha() for ch in tx)>=6 and max(w[5] for w in l if len(w[0])>=3 or len(l)==1 or w is l[0])>=70: ach.append('LEGENDA '+tx[:40])
    for n,x,y,w,h in selos(q): ach.append(f'SELO {n} {w}x{h}@{x},{y}')
    for x,y,w,h in rabiscos(q): ach.append(f'RABISCO {w}x{h}@{x},{y}')
    return sorted(set(ach))
def clipes():
    from blocks import SRC
    return [(i+1,c['src'],SRC[c['src']],round(c['in'],2),round(c['out'],2)) for i,c in enumerate(json.load(open(AQUI+'/plan.json'))['clips'])]
assin=lambda c:f'{c[2]}@{c[3]:.2f}-{c[4]:.2f}'
def rodar(orc=150):
    """devolve (faltam, falhas)"""
    t0=time.time();C=jl(CACHE,{});C=C if C.get('_v')==V else {'_v':V};OK=jl(AQUI+'/ocr_ok.json',{}).get('ok',{});falta=[];falhas=[]
    for c in clipes():
        k=assin(c)
        if k not in C:
            if time.time()-t0>orc: falta.append(c[0]);continue
            qs=[];ts=[];ult=None
            for t,q in quadros(fonte(c[2]),c[3],c[4]):
                if ult is None or not igual(ult,q): qs.append(q.copy());ult=q
                ts.append((t,len(qs)-1))          # quadro repetido herda o resultado do quadro igual (senão o trecho ruim sairia curto)
            with ThreadPoolExecutor(os.cpu_count() or 2) as ex: r=list(ex.map(analisar,qs))
            C[k]=[[t,r[i]] for t,i in ts if r[i]];json.dump(C,open(CACHE,'w'),ensure_ascii=False)
        livre=OK.get(c[1],[])+OK.get(c[2],[])
        falhas+=[(c[0],c[1],t,a) for t,a in C[k] if not any(x<=t<=y for x,y in livre)]
    return falta,falhas
def varrer(letra,orc=150):
    """fonte INTEIRA, 1 quadro a cada 2 s, em pedaços de 60 s (retomável): já marca em bad_auto.json tudo que tem legenda/selo"""
    from blocks import SRC
    t0=time.time();f=fonte(SRC[letra]);C=jl(CACHE,{});C=C if C.get('_v')==V else {'_v':V}
    D=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f]));falta=0;ruim=[]
    for a in range(0,int(D),60):
        k=f'{SRC[letra]}#{a}'
        if k not in C:
            if time.time()-t0>orc: falta+=1;continue
            qs=[];ts=[];ult=None
            for t,q in quadros(f,a,min(a+60,D-.2),.5):
                if ult is None or not igual(ult,q): qs.append(q.copy());ult=q
                ts.append((t,len(qs)-1))
            with ThreadPoolExecutor(os.cpu_count() or 2) as ex: r=list(ex.map(analisar,qs))
            C[k]=[[t,r[i]] for t,i in ts if r[i]];json.dump(C,open(CACHE,'w'),ensure_ascii=False)
        ruim+=C[k]
    print(f'fonte {letra}: faltam {falta} pedaços; {len(ruim)} quadros com texto/selo')
    if falta: return 1
    J=[]
    for t,_ in ruim:
        if J and t-2.2<=J[-1][1]: J[-1][1]=round(t+2.2,1)
        else: J.append([round(max(0,t-2.2),1),round(t+2.2,1)])
    B=jl(AQUI+'/bad_auto.json',{});B[letra]=B.get(letra,[])+[x for x in J if x not in B.get(letra,[])];json.dump(B,open(AQUI+'/bad_auto.json','w'))
    print('  trechos proibidos:',J);return 0
def folha():
    import cv2,numpy as np
    os.makedirs(AQUI+'/sheets',exist_ok=True);cs=clipes();fs=[];N=6
    for p in range(0,len(cs),6):
        lin=[]
        for c in cs[p:p+6]:
            d=c[4]-c[3];qs=[q for _,q in quadros(fonte(c[2]),c[3],c[4]-.05,max(N/d,.05))][:N]
            qs=[cv2.resize(q,(480,270),interpolation=cv2.INTER_AREA) for q in qs]+[np.zeros((270,480,3),np.uint8)]*(N-len(qs))
            r=np.hstack(qs);cv2.rectangle(r,(0,0),(210,30),(0,0,0),-1);cv2.putText(r,f'g{c[0]:02d} {c[1]} {c[3]:.0f}s',(6,22),0,.7,(255,255,255),2);lin.append(r)
        f=f'{AQUI}/sheets/revisao_{p//6+1}.jpg';cv2.imwrite(f,np.vstack(lin),[1,82]);fs.append(f)
    json.dump([assin(c) for c in cs],open(AQUI+'/sheets/revisao_folhas.json','w'));return fs
def checar():
    """trava usada pelo mkspec.py: lista de problemas (vazia = liberado)"""
    falta,falhas=rodar(0);R=set(jl(REV,[]));pr=[]
    if falta: pr.append(f'parte automática não rodou nos clipes {falta}: python3 gate_texto_queimado.py')
    if falhas: pr.append(f'texto queimado em {len(falhas)} quadro(s): '+'; '.join(f'g{a:02d} {t:.1f}s {x[0]}' for a,_,t,x in falhas[:5]))
    nr=[c[0] for c in clipes() if assin(c) not in R]
    if nr: pr.append(f'clipes sem revisão visual {nr}: --folha, OLHAR, --aprovar')
    return pr
if __name__=='__main__':
    a=sys.argv[1:]
    if '--varrer' in a: i=a.index('--varrer');sys.exit(varrer(a[i+1],float(a[i+2]) if len(a)>i+2 else 150))
    if '--folha' in a: print('\n'.join(folha()));sys.exit()
    if '--aprovar' in a:
        alvo=a[a.index('--aprovar')+1];vis=set(jl(AQUI+'/sheets/revisao_folhas.json',[]));R=set(jl(REV,[]));cs=clipes()
        sel=[c for c in cs if alvo=='todos' or str(c[0]) in alvo.split(',')];sem=[c[0] for c in sel if assin(c) not in vis]
        if sem: sys.exit(f'clipes {sem} não estão nas folhas atuais: rode --folha e olhe antes de aprovar')
        json.dump(sorted(R|{assin(c) for c in sel}),open(REV,'w'),indent=0);print('aprovados',len(sel));sys.exit()
    num=[x for x in a if not x.startswith('--')];falta,falhas=rodar(float(num[0]) if num else 150)
    print('GATE TEXTO QUEIMADO: faltam',len(falta),'clipes; FALHAS',len(falhas))
    for i,s,t,x in falhas: print(f'  g{i:02d} fonte {s} t={t:.1f}s: '+' | '.join(x)[:150])
    if '--aplicar' in a and falhas:
        f=AQUI+'/bad_auto.json';B=jl(f,{})
        for _,s,t,_x in falhas: B.setdefault(s,[]).append([round(t-1.1,1),round(t+1.1,1)])
        json.dump(B,open(f,'w'));print('bad_auto.json atualizado: rode build.py de novo')
    sys.exit(1 if falta or falhas else 0)
