#!/usr/bin/env python3
"""SFX do vídeo em trilha separada, JÁ DESLOCADO pela propaganda: eventos depois de PROMO_T andam +dur da promo; os SFX da promo entram em PROMO_T."""
import json,subprocess,os
H=os.path.dirname(os.path.abspath(__file__));import sys;sys.path.insert(0,H);import promo as PR;PT,RS,_l,_n=PR.cut()
PRO=PR.PRO
PD=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',PR.PROMO_VIDEO]))
EV=json.load(open(H+'/ev.json'));VOL={'whoosh':.20,'pop':.22,'tick':.15,'hit':.35};G=.5
inp=[];fc=[];lab=[]
_EV=[(t,k) for t,k in EV['ev'] if t<=PT or t>=RS]
for i,(t,k) in enumerate(_EV):
    t2=t+((PD-(RS-PT)) if t>=RS else 0);ms=int(t2*1000)
    inp+=['-i',f'{H}/engine/assets/sfx/{k}.wav']
    fc.append(f'[{i}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={VOL.get(k,.2)*G*2:.3f},adelay={ms}|{ms}[s{i}]');lab.append(f'[s{i}]')
n=len(lab);inp+=['-i',PR.PROMO_SFX];ms=int(PT*1000)
fc.append(f'[{n}:a]aformat=sample_rates=48000:channel_layouts=stereo,adelay={ms}|{ms}[sp]');lab.append('[sp]')
tot=EV['dur']+PD-(RS-PT)+7
fc.append(''.join(lab)+f'amix=inputs={len(lab)}:normalize=0:duration=longest,apad,atrim=0:{tot:.3f}[out]')
out=H+'/'+PR.SLUG+'_sfx_trilha_separada.wav'
subprocess.run(['ffmpeg','-v','error','-y']+inp+['-filter_complex',';'.join(fc),'-map','[out]','-c:a','pcm_s16le',out],check=True);print('ok',out,tot)
