#!/usr/bin/env python3
"""Pós-processo do rascunho CapCut (trilhas bem separadas, tudo editável 1 clique + delete):
 - animacao / prints: janelas do overlay separadas por tipo (A = animação sobre A-roll, P = print com marca-texto)
 - avatar: avatar do KIT (loop alpha) no lugar do avatar do pacote de marca
 - SFX: UM segmento por efeito (não um áudio contínuo)
 - legendas nativas do usuário reinjetadas (trilha de texto própria)"""
import json,uuid,os,glob,shutil,re
from copy import deepcopy
import os as _os,sys as _sys;_sys.path.insert(0,_os.path.dirname(_os.path.abspath(__file__)));import promo as PR
D=PR.DRAFT
H=PR.PASTA+'/animacao'
SFX=os.path.expanduser('~/mnt/Tecnologia/.claude/skills/animacao-narracao/assets/sfx')
import sys;sys.path.insert(0,os.path.expanduser('~/mnt/Tecnologia/.claude/skills/animacao-narracao/scripts/capcut'))
import native_captions as NC
# legendas: (1) as feitas à mão pelo usuário têm prioridade; (2) senão, nativas geradas (ATIVO POR PADRÃO; NATIVE_CAPTIONS=0 ou animacao/native_captions.off desliga)
if os.path.exists(H+'/legendas_usuario.json'): LEG=json.load(open(H+'/legendas_usuario.json'))
elif NC.enabled(H): LEG=NC.build(H+'/transcription.json')
else: LEG={'tracks':[],'materials':{}}
PLAN=json.load(open(H+'/plan.json'));EV=json.load(open(H+'/ev.json'))['ev']
VOL={'whoosh':.20,'pop':.22,'tick':.15,'hit':.35};SFX_GAIN=0.5      # mesmo ganho efetivo da trilha contínua anterior
import sys;sys.path.insert(0,H);import promo as PR;PT,RS,_l,_n=PR.cut();_pv=PR.PROMO_VIDEO
import subprocess as _sp
PD=float(_sp.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',_pv]))
SHIFT=lambda t:(t if t<=PT else t+PD-(RS-PT))
PEV=json.load(open(PR.PROMO_EV))['ev']
def uid(): return str(uuid.uuid4()).upper()
def wav_dur(n):
    import subprocess;return int(float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f'{SFX}/{n}.wav']))*1e6)
for n in VOL: shutil.copyfile(f'{SFX}/{n}.wav',f'{D}/media/sfx_{n}.wav')
def clone_refs(seg,byid,M):
    refs=[]
    for r in seg.get('extra_material_refs',[]):
        k,m=byid[r];m2=deepcopy(m);m2['id']=uid();M[k].append(m2);refs.append(m2['id'])
    return refs
def fix(path):
    d=json.load(open(path));M=d['materials']
    byid={m['id']:(k,m) for k,v in M.items() if isinstance(v,list) for m in v if isinstance(m,dict) and 'id' in m}
    tr=d['tracks']
    final=next(t for t in tr if t.get('name')=='final'); fstart=final['segments'][0]['target_timerange']['start']
    # 1) overlay -> animacao + prints
    ov=next(t for t in tr if t.get('name')=='overlay'); assert len(ov['segments'])==len(PLAN['windows'])
    oseg0=deepcopy(ov['segments'][0]);ovpos=tr.index(ov)
    tA={'id':uid(),'type':'video','name':'animacao','segments':[],'flag':0,'attribute':0,'is_default_name':False}
    tP={'id':uid(),'type':'video','name':'prints','segments':[],'flag':0,'attribute':0,'is_default_name':False}
    for s,w in zip(ov['segments'],PLAN['windows']): (tP if w['k']=='P' else tA)['segments'].append(s)
    tr[ovpos:ovpos+1]=[t for t in (tA,tP) if t['segments']]
    # 2) avatar do kit
    ia=[i for i,t in enumerate(tr) if t.get('name')=='avatar'];pos=ia[0];tr.pop(pos)
    kind,omat=byid[oseg0['material_id']]
    mat=deepcopy(omat);mid=uid();mat.update(id=mid,duration=10_000_000,path=omat['path'].rsplit('/',1)[0]+'/avatar_loop.mov',material_name='avatar_loop.mov');M[kind].append(mat)
    segs=[];L=10_000_000
    for a0,a1 in [(0,fstart)]:   # avatar CONTÍNUO, inclusive durante a propaganda (pedido do usuário 21/12/2026)
        t=a0
        while t<a1:
            dur=min(L,a1-t);s=deepcopy(oseg0);s['id']=uid();s['material_id']=mid
            s['target_timerange']={'start':t,'duration':dur};s['source_timerange']={'start':0,'duration':dur};s['render_index']=3
            s['extra_material_refs']=clone_refs(oseg0,byid,M);segs.append(s);t+=dur
    tr.insert(pos,{'id':uid(),'type':'video','name':'avatar','segments':segs,'flag':0,'attribute':0,'is_default_name':False})
    # 3) SFX: um segmento por efeito
    st=next(t for t in tr if t.get('name')=='SFX');aseg0=deepcopy(st['segments'][0]);akind,amat0=byid[aseg0['material_id']]
    mats={}
    for n in VOL:
        m=deepcopy(amat0);m.update(id=uid(),duration=wav_dur(n),path=amat0['path'].rsplit('/',1)[0]+f'/sfx_{n}.wav',name=f'sfx_{n}.wav' if 'name' in m else m.get('name'));
        if 'material_name' in m: m['material_name']=f'sfx_{n}.wav'
        M[akind].append(m);mats[n]=m
    ss=[]
    _EVS=sorted([(SHIFT(t),k) for t,k in EV if t<=PT or t>=RS]+[(PT+t,k) for t,k in PEV])
    for tsec,n in _EVS:
        if n not in VOL: continue
        dur=mats[n]['duration'];s=deepcopy(aseg0);s['id']=uid();s['material_id']=mats[n]['id']
        s['target_timerange']={'start':int(tsec*1e6),'duration':dur};s['source_timerange']={'start':0,'duration':dur};s['volume']=VOL[n]*SFX_GAIN
        s['extra_material_refs']=clone_refs(aseg0,byid,M);ss.append(s)
    hits=[x for x in ss if x['material_id']==mats['hit']['id']];st['segments']=[x for x in ss if x['material_id']!=mats['hit']['id']]
    th=deepcopy(st);th['id']=uid();th['name']='SFX hits';th['segments']=hits;tr.insert(tr.index(st)+1,th)   # o usuário separou os "hit" numa trilha própria (21/12/2026)
    # 4) legendas do usuário (deslocadas pela propaganda)
    if not d.get('_leg_shifted_'):
        for t_ in LEG['tracks']:
            for sg in t_['segments']:
                if sg['target_timerange']['start']>=int(RS*1e6)-1000 and not sg.get('_sh'): sg['target_timerange']['start']+=int((PD-(RS-PT))*1e6);sg['_sh']=1
    for k,v in LEG['materials'].items():
        M.setdefault(k,[]);have={m['id'] for m in M[k]};M[k]+=[m for m in v if m['id'] not in have]
    ni=[i for i,t in enumerate(tr) if t['type']=='audio'][0]
    for t in LEG['tracks']:
        if not any(x['id']==t['id'] for x in tr): tr.insert(ni,t)
    json.dump(d,open(path,'w'),ensure_ascii=False,separators=(',',':'))
    print(path[-45:],[(t.get('name') or t['type'],len(t['segments'])) for t in tr])
for p in [D+'/draft_info.json',D+'/draft_content.json']+glob.glob(D+'/Timelines/*/draft_info.json'): fix(p)

# ---- GATE: toda mídia do rascunho existe em <draft>/media (senão o CapCut abre "Media Not Found / Vincular mídia") ----
_av=H+'/ov/avatar_loop.mov'
if os.path.exists(_av) and not os.path.exists(D+'/media/avatar_loop.mov'): shutil.copyfile(_av,D+'/media/avatar_loop.mov'); print('avatar_loop.mov copiado para media/')
_miss=set()
for _p in [D+'/draft_info.json',D+'/draft_content.json']+glob.glob(D+'/Timelines/*/draft_info.json'):
    for _m in re.findall(r'"path":"([^"]+)"',open(_p,encoding='utf8').read()):
        _f=_m.replace('##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##',D) if 'draftpath_placeholder' in _m else _m
        if _f.startswith('/') and not os.path.exists(_f) and not _f.startswith('/Applications') and '/Resources/' not in _f and 'com.lveditor' not in _f.split('/media/')[0] : _miss.add(_f)
        elif 'draftpath_placeholder' in _m and not os.path.exists(_f): _miss.add(_f)
print('GATE MÍDIA:','FALTAM '+str(len(_miss))+' arquivos '+str(sorted(_miss)[:5]) if _miss else 'ok, toda mídia presente em media/')
if _miss: sys.exit(1)
