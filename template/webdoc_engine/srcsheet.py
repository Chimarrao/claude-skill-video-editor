"""Folha densa por fonte de B-roll (64 quadros, rótulo = segundo da fonte). Uso: python3 srcsheet.py <letra...>  -> sheets/src_<letra>.jpg"""
import sys,glob,subprocess,os
from concurrent.futures import ThreadPoolExecutor
from PIL import Image,ImageDraw
from blocks import SRC
H=os.path.abspath(os.path.dirname(os.path.abspath(__file__))+'/..')
N=64;C=8;W,Hh=160,90
def one(a):
    f,t,o=a
    if not os.path.exists(o): subprocess.run(['ffmpeg','-v','error','-y','-ss',f'{t:.1f}','-i',f,'-frames:v','1','-vf',f'scale={W}:{Hh}','-q:v','6',o])
for L in sys.argv[1:]:
    f=glob.glob(f'{H}/Assets/videos/{SRC[L]}*')[0]
    dur=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f]))
    os.makedirs('/tmp/ss',exist_ok=True);ts=[dur*(k+.5)/N for k in range(N)]
    jobs=[(f,t,f'/tmp/ss/{L}_{k}.jpg') for k,t in enumerate(ts)]
    with ThreadPoolExecutor(4) as ex: list(ex.map(one,jobs))
    S=Image.new('RGB',(W*C,(Hh+12)*(N//C)),'black');d=ImageDraw.Draw(S)
    for k,(f_,t,o) in enumerate(jobs):
        x,y=(k%C)*W,(k//C)*(Hh+12)
        if os.path.exists(o): S.paste(Image.open(o),(x,y+12))
        d.text((x+2,y),f'{t:.0f}s',fill='yellow')
    S.save(f'sheets/src_{L}.jpg',quality=70);print(L,round(dur),'ok')
