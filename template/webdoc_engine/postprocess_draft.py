#!/usr/bin/env python3
"""Pós-processo do rascunho CapCut: avatar do KIT (loop alpha) no lugar do avatar do pacote de marca; legendas nativas do usuário reinjetadas (trilha de texto própria)."""
import json,uuid,os,glob,sys
from copy import deepcopy
D=os.path.expanduser('~/mnt/com.lveditor.draft/LiberNT')
H=os.path.expanduser('~/mnt/Tecnologia/LiberNT/animacao')
LEG=json.load(open(H+'/legendas_usuario.json'))
def uid(): return str(uuid.uuid4()).upper()
def fix(path):
    d=json.load(open(path));M=d['materials']
    byid={m['id']:(k,m) for k,v in M.items() if isinstance(v,list) for m in v if isinstance(m,dict) and 'id' in m}
    tr=d['tracks']
    # 1) tira avatar do pacote de marca
    ia=[i for i,t in enumerate(tr) if t.get('name')=='avatar']
    assert ia,'sem trilha avatar'
    final=next(t for t in tr if t.get('name')=='final'); fstart=final['segments'][0]['target_timerange']['start']
    ov=next(t for t in tr if t.get('name')=='overlay'); oseg=ov['segments'][0]
    pos=ia[0]; tr.pop(pos)
    # 2) avatar do kit em loop de 10 s
    kind,omat=byid[oseg['material_id']]
    mat=deepcopy(omat);mid=uid();mat.update(id=mid,duration=10_000_000,path=omat['path'].rsplit('/',1)[0]+'/avatar_loop.mov',material_name='avatar_loop.mov')
    M[kind].append(mat)
    segs=[];t=0;L=10_000_000
    while t<fstart:
        dur=min(L,fstart-t);s=deepcopy(oseg);s['id']=uid();s['material_id']=mid
        s['target_timerange']={'start':t,'duration':dur};s['source_timerange']={'start':0,'duration':dur}
        refs=[]
        for r in oseg.get('extra_material_refs',[]):
            k,m=byid[r];m2=deepcopy(m);m2['id']=uid();M[k].append(m2);refs.append(m2['id'])
        s['extra_material_refs']=refs;segs.append(s);t+=dur
    tr.insert(pos,{'id':uid(),'type':'video','name':'avatar','segments':segs,'flag':0,'attribute':0,'is_default_name':False})
    # 3) legendas do usuário (trilha de texto separada)
    for k,v in LEG['materials'].items():
        M.setdefault(k,[]);have={m['id'] for m in M[k]}
        M[k]+= [m for m in v if m['id'] not in have]
    ni=[i for i,t in enumerate(tr) if t['type']=='audio'][0]
    for t in LEG['tracks']:
        if not any(x['id']==t['id'] for x in tr): tr.insert(ni,t)
    json.dump(d,open(path,'w'),ensure_ascii=False,separators=(',',':'))
    print(path[-60:],len(segs),'segs avatar;',sum(len(t['segments']) for t in LEG['tracks']),'legendas')
for p in [D+'/draft_info.json',D+'/draft_content.json']+glob.glob(D+'/Timelines/*/draft_info.json'): fix(p)
