#!/usr/bin/env python3
"""plan.json + janelas renderizadas -> capcut_spec.json (B-roll 2x, overlay só nas janelas, avatar kit separado)."""
import json,glob,subprocess,os,sys
import os as _os,sys as _sys;_sys.path.insert(0,_os.path.dirname(_os.path.abspath(__file__)));import promo as PR
H=PR.PASTA; A=H+'/animacao'
from blocks import SRC
import gate_qualidade_broll as GQ
if not GQ.check(False): print('!! GATE QUALIDADE B-ROLL reprovado (rode python3 gate_qualidade_broll.py)');sys.exit(1)
import gate_texto_queimado as GT
_g=GT.checar()
if _g: print('!! GATE TEXTO QUEIMADO: rascunho bloqueado\n   - '+'\n   - '.join(_g));sys.exit(1)
P=json.load(open(A+'/plan.json'))
dur={};F={}
for k,v in SRC.items():
    f=glob.glob(f'{H}/Assets/videos/{v}*')[0];F[k]=f
    dur[k]=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f]))
import promo as PR
PT,RS,_l,_n=PR.cut();_e=PR.gate(PT,RS,_l,_n)
if _e: print('!! GATE corte da propaganda:',_e);sys.exit(1)
PRO=PR.PRO
clips=[];bad=0
for i,c in enumerate(P['clips']):
    e_=c['t']+c['dur']
    if e_<=PT+1e-6 or c['t']>=RS-1e-6: pass
    elif e_<=RS+1e-6: continue                       # clipe todo dentro do trecho removido
    else:
        d=RS-c['t'];c=dict(c);c['in']+=d*c['speed'];c['t']=RS;c['dur']-=d   # começa depois do corte
    if c['dur']<2.0 and c['t']>=RS-1e-6 and c['t']<RS+3: continue
    if c['out']>dur[c['src']]-(.05 if c.get('fixo') else .5): print('!! fora da fonte',c);bad+=1
    clips.append({'file':F[c['src']],'in':c['in'],'out':c['out'],'speed':c['speed'],'t_start':c['t'],'item':f'f{i+1:02d}'})
for w in P['windows']:
    assert not (w['s']<RS-1e-6 and w['e']>PT+1e-6 and not (w['e']<=PT+1e-6)),('janela cruza o corte da propaganda',w)
parts=[]
for k,w in enumerate(P['windows']):
    f=f'{A}/ov/w{k:03d}.mov'; assert os.path.exists(f),f
    parts.append({'file':f,'start':w['s'],'duration':round(w['e']-w['s'],3)})
spec={'name':PR.NOME,'voice':H+'/pronto.wav','overlay':parts[0]['file'],'overlay_parts':parts,
 'filler':A+'/fundo_preenchimento_'+PR.SLUG+'.mp4','clips':clips,
 'sfx':{'file':A+'/'+PR.SLUG+'_sfx_trilha_separada.wav','volume':0.5,'shifted':True},'brand':{'final_before_end':6.9}}
if PR.PECA: spec['brand'].update(promo_t=PT,promo_resume=RS,custom_promo={'video':PR.PROMO_VIDEO,'audio':PR.PROMO_AUDIO})
json.dump(spec,open(A+'/capcut_spec.json','w'),indent=1)
print(len(clips),'clipes 2x',len(parts),'janelas','ERROS' if bad else 'ok')
sys.exit(1 if bad else 0)
