#!/usr/bin/env python3
"""Legendas NATIVAS do CapCut (texto editável, 1 segmento por frase, tempos por palavra).
Estilo aprendido do rascunho do usuário (LiberNT, 11/12): minúsculas, sem pontuação, ~31 caracteres (máx ~50),
fonte branca tam. 7, y=-0.73 (abaixo, centralizada), trilha de texto própria separada de animação.
Uso (módulo):  from native_captions import build ;  LEG = build(transcription_json_path)  -> {'tracks':[..],'materials':{'texts':[..],'material_animations':[..]}}
O resultado tem o mesmo formato de legendas_usuario.json e é injetado pelo postprocess_draft.py.
ATIVO POR PADRÃO; desligue com NATIVE_CAPTIONS=0 (ou, num projeto, com o arquivo animacao/native_captions.off).
Se existir animacao/legendas_usuario.json (legendas feitas à mão pelo usuário), ELAS têm prioridade."""
import json,os,re,uuid
from copy import deepcopy
HERE=os.path.dirname(os.path.abspath(__file__))
MODEL=os.path.join(HERE,'..','..','template','legendas','legenda_modelo_capcut.json')
MAXC,MAXW,GAP=34,7,.40
STOP={'a','o','as','os','um','uma','de','da','do','das','dos','e','em','no','na','nos','nas','para','pra','por','com','que','se','ou','mas','ao','à','pro'}
def uid(): return str(uuid.uuid4()).upper()
def enabled(proj_dir):
    if os.environ.get('NATIVE_CAPTIONS','1')=='0': return False
    return not os.path.exists(os.path.join(proj_dir,'native_captions.off'))
def chunks(tr):
    out=[];cur=[]
    def flush():
        nonlocal cur
        if cur: out.append(cur);cur=[]
    prev_end=None
    for sg in tr['segments']:
        for w in sg.get('words',[]):
            t=w['w'].strip()
            if not t: continue
            if prev_end is not None and w['s']-prev_end>GAP: flush()
            cur.append((t,w['s'],w['e']));prev_end=w['e']
            txt=' '.join(x[0] for x in cur)
            if re.search(r'[.?!;:]$',t) or (t.endswith(',') and len(txt)>=16): flush()
            elif len(txt)>=MAXC or len(cur)>=MAXW:
                carry=[]
                while len(cur)>2 and cur[-1][0].lower().strip(',') in STOP: carry.insert(0,cur.pop())
                flush();cur=carry
    flush();return out
def clean(ws):
    ws=[(re.sub(r'[.,;:!?…]+$','',t),s,e) for t,s,e in ws]
    t0=ws[0][0]
    if t0[:1].isupper() and not t0.isupper() and not re.match(r'^[A-Z][a-z]*[A-Z0-9]',t0): ws[0]=(t0[0].lower()+t0[1:],ws[0][1],ws[0][2])
    return ws
def build(transcription_path):
    M=json.load(open(MODEL));tr=json.load(open(transcription_path))
    track=deepcopy(M['track']);track['id']=uid();track['segments']=[];texts=[];anims=[]
    for ws in chunks(tr):
        ws=clean(ws);ws=[w for w in ws if w[0]]
        if not ws: continue
        text=' '.join(w[0] for w in ws);s0=ws[0][1];s1=max(ws[-1][2],s0+.4)
        m=deepcopy(M['text']);m['id']=uid();a=deepcopy(M['anim']);a['id']=uid()
        for k in ('content','base_content'):
            c=json.loads(m[k]);c['text']=text;c['styles'][0]['range']=[0,len(text)];m[k]=json.dumps(c,ensure_ascii=False)
        m['recognize_text']=text;m['recognize_task_id']=''
        st=[];en=[];tx=[]
        for i,(t,a0,a1) in enumerate(ws):
            if i: st.append(int((a0-s0)*1000));en.append(int((a0-s0)*1000));tx.append(' ')
            st.append(int((a0-s0)*1000));en.append(int((a1-s0)*1000));tx.append(t)
        m['words']={'start_time':st,'end_time':en,'text':tx}
        sg=deepcopy(M['segment']);sg['id']=uid();sg['material_id']=m['id'];sg['extra_material_refs']=[a['id']]
        sg['target_timerange']={'start':int(s0*1e6),'duration':int((s1-s0)*1e6)}
        track['segments'].append(sg);texts.append(m);anims.append(a)
    return {'tracks':[track],'materials':{'texts':texts,'material_animations':anims}}
if __name__=='__main__':
    import sys;L=build(sys.argv[1]);print(len(L['tracks'][0]['segments']),'legendas');print([json.loads(m['content'])['text'] for m in L['materials']['texts'][:8]])
