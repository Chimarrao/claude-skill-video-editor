#!/usr/bin/env python3
"""plan.json + janelas renderizadas -> capcut_spec.json (B-roll 2x, overlay só nas janelas, avatar kit separado)."""
import json,glob,subprocess,os,sys
H=os.path.expanduser('~/mnt/Tecnologia/Windows Modificado'); A=H+'/animacao'
from blocks import SRC
P=json.load(open(A+'/plan.json'))
dur={};F={}
for k,v in SRC.items():
    f=glob.glob(f'{H}/Assets/videos/{v}*')[0];F[k]=f
    dur[k]=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f]))
clips=[];bad=0
for i,c in enumerate(P['clips']):
    if c['out']>dur[c['src']]-(.05 if c.get('fixo') else .5): print('!! fora da fonte',c);bad+=1
    clips.append({'file':F[c['src']],'in':c['in'],'out':c['out'],'speed':c['speed'],'t_start':c['t'],'item':f'f{i+1:02d}'})
parts=[]
for k,w in enumerate(P['windows']):
    f=f'{A}/ov/w{k:03d}.mov'; assert os.path.exists(f),f
    parts.append({'file':f,'start':w['s'],'duration':round(w['e']-w['s'],3)})
spec={'name':'Windows Modificado','voice':H+'/pronto.wav','overlay':parts[0]['file'],'overlay_parts':parts,
 'filler':A+'/fundo_preenchimento_WindowsModificado.mp4','clips':clips,
 'sfx':{'file':A+'/WindowsModificado_sfx_trilha_separada.wav','volume':0.5},'brand':{'final_before_end':6.9}}
json.dump(spec,open(A+'/capcut_spec.json','w'),indent=1)
print(len(clips),'clipes 2x',len(parts),'janelas','ERROS' if bad else 'ok')
sys.exit(1 if bad else 0)
