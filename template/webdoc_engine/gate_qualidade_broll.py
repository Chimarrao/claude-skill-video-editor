#!/usr/bin/env python3
"""GATE QUALIDADE DO B-ROLL (regra do canal, 21/12/2026): todo B-roll usado tem que ter 1080p (altura == 1080).
 - < 1080 (720, 480, 360...): REPROVA. Nunca converter/ampliar 720 para 1080. Exceção só quando NÃO EXISTE versão melhor: declarar em blocks.py
   LOWRES_OK={'<id da fonte>':'motivo (ex.: só existe em 720p no YouTube)'} — a exceção é listada no relatório para o usuário saber.
 - > 1080 (1440p/4K): REPROVA até converter para 1080p com scripts/broll/converter_para_1080.sh (lanczos, crf baixo). Por enquanto o foco é 1080p; 4K virá depois.
 - Baixar sempre com scripts/broll/baixar_1080.sh (seleciona o melhor stream <= 1080p).
Uso: python3 gate_qualidade_broll.py   (na pasta animacao/; lê blocks.SRC, plan.json e ../Assets/videos). Retorna 1 se reprovar."""
import json,glob,os,subprocess,sys
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,H)
import blocks as B
def vdir():
    for c in (H+'/../Assets/videos',H+'/Assets/videos'):
        if os.path.isdir(c): return os.path.abspath(c)
    return None
def check(verbose=True):
    V=vdir(); P=json.load(open(H+'/plan.json')) if os.path.exists(H+'/plan.json') else None
    used=sorted({c['src'] for c in P['clips']}) if P else sorted(B.SRC)
    ok_low=getattr(B,'LOWRES_OK',{}); bad=[]; exc=[]
    for k in used:
        fs=glob.glob(f'{V}/{B.SRC[k]}*.mp4')+glob.glob(f'{V}/{B.SRC[k]}*.mkv')+glob.glob(f'{V}/{B.SRC[k]}*.webm')
        fs=[f for f in fs if '.f' not in os.path.basename(f).split(' - ')[0][-5:]]
        if not fs: bad.append((k,B.SRC[k],'arquivo não encontrado')); continue
        h=int(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=height','-of','csv=p=0',fs[0]]).split()[0])
        if verbose: print(f'  fonte {k} {B.SRC[k]}: {h}p')
        if h==1080: continue
        if h<1080:
            if B.SRC[k] in ok_low or k in ok_low: exc.append((k,B.SRC[k],h,ok_low.get(B.SRC[k]) or ok_low.get(k)))
            else: bad.append((k,B.SRC[k],f'{h}p < 1080p: baixar em 1080p (baixar_1080.sh) ou trocar a fonte; NUNCA ampliar 720p'))
        else: bad.append((k,B.SRC[k],f'{h}p > 1080p: converter com converter_para_1080.sh'))
    for e in exc: print('  EXCEÇÃO de qualidade declarada:',e)
    print('GATE QUALIDADE B-ROLL:','REPROVADO' if bad else 'ok (todo B-roll em 1080p'+(f', {len(exc)} exceção(ões) declarada(s))' if exc else ')'))
    for b in bad: print('   ',b)
    return not bad
if __name__=='__main__': sys.exit(0 if check() else 1)
