#!/usr/bin/env python3
"""Transcreve ../pronto.wav com tempo por palavra -> transcription.json + transcription.txt (faster-whisper, pedaços de 60 s, retomável).
Uso: python3 tr.py [orçamento_s=130]   repetir até "transcrição completa". Áudio trocado = os pedaços antigos são descartados sozinhos.
vocabulario.txt (opcional): nomes próprios do vídeo separados por vírgula; ajuda o reconhecimento. M=medium troca o modelo."""
import sys,json,os,time,subprocess,hashlib,glob
A=os.path.dirname(os.path.abspath(__file__));os.chdir(A);orc=float(sys.argv[1]) if len(sys.argv)>1 else 130
WAV='../pronto.wav';assert os.path.exists(WAV),'falta o áudio: '+os.path.abspath(WAV)
os.environ.setdefault('HF_HOME',os.path.expanduser('~/mnt/Tecnologia/.hf_cache'))   # o disco do VM é pequeno; o modelo fica na pasta do canal
CH=60;os.makedirs('chunks',exist_ok=True);sig=hashlib.sha1(open(WAV,'rb').read()).hexdigest()+os.environ.get('M','small')
if not os.path.exists('chunks/sig') or open('chunks/sig').read()!=sig:
    for f in glob.glob('chunks/c*.json'): os.replace(f,f+'.antigo')
    subprocess.run(['ffmpeg','-v','error','-y','-i',WAV,'-ac','1','-ar','16000','a16.wav'],check=True);open('chunks/sig','w').write(sig)
dur=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0','a16.wav']));n=int(dur//CH)+(dur%CH>.05)
VOC='Linux, Ubuntu, Debian, Fedora, Arch, Mint, kernel, systemd, apt, snap, Flatpak, SSH, Docker, Windows, GitHub'
if os.path.exists('vocabulario.txt'): VOC=open('vocabulario.txt',encoding='utf8').read().strip()+', '+VOC
falta=[i for i in range(n) if not os.path.exists(f'chunks/c{i:02d}.json')]
if falta:
    from faster_whisper import WhisperModel
    t0=time.time();m=WhisperModel(os.environ.get('M','small'),device='cpu',compute_type='int8',cpu_threads=os.cpu_count() or 4)
    for i in list(falta):
        if time.time()-t0>orc: break
        subprocess.run(['ffmpeg','-v','error','-y','-ss',str(i*CH),'-t',str(CH),'-i','a16.wav','/tmp/tr_c.wav'],check=True)
        out=[{'s':round(s.start+i*CH,2),'e':round(s.end+i*CH,2),'text':s.text.strip(),'words':[{'w':w.word.strip(),'s':round(w.start+i*CH,2),'e':round(w.end+i*CH,2)} for w in s.words]} for s in m.transcribe('/tmp/tr_c.wav',language='pt',word_timestamps=True,initial_prompt=VOC,beam_size=3,vad_filter=False)[0]]
        json.dump(out,open(f'chunks/c{i:02d}.json','w'),ensure_ascii=False);falta.remove(i);print('pedaço',i+1,'de',n,flush=True)
if falta: print('faltam',len(falta),'pedaços: rode de novo');sys.exit(1)
S=[s for i in range(n) for s in json.load(open(f'chunks/c{i:02d}.json'))]
json.dump({'segments':S},open('transcription.json','w'),ensure_ascii=False)
open('transcription.txt','w',encoding='utf8').write('\n'.join(f"{s['s']:7.1f}-{s['e']:7.1f} {s['text']}" for s in S))
W=[w for s in S for w in s['words']];g=sorted(((b['s']-a['e'],a['e'],b['s']) for a,b in zip(W,W[1:])),reverse=True)[:3]
print('transcrição completa:',len(W),'palavras; maiores silêncios (candidatos à propaganda):',[(round(d,1),round(a,1),round(b,1)) for d,a,b in g])
