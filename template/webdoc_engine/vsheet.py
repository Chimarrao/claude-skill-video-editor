import sys,glob,subprocess,os
from PIL import Image,ImageDraw
A=os.path.dirname(os.path.abspath(__file__));V=os.path.abspath(A+'/../Assets/videos');os.makedirs('/tmp/tv',exist_ok=True);os.makedirs(A+'/sheets',exist_ok=True)
fs=sorted(f for f in glob.glob(V+'/*.mp4') if (not os.environ.get('ONLY') or os.path.basename(f)[:11] in os.environ['ONLY'].split()));N=6;W,Hh=213,120;per=8
for s in range(0,len(fs),per):
    ch=fs[s:s+per];S=Image.new('RGB',(W*N,(Hh+14)*len(ch)),'black');d=ImageDraw.Draw(S)
    for r,f in enumerate(ch):
        dur=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f]))
        d.text((3,r*(Hh+14)+1),f'{os.path.basename(f)[:11]} {dur:.0f}s {os.path.basename(f)[14:60]}',fill='yellow')
        for k in range(N):
            t=dur*(k+.5)/N;o=f'/tmp/tv/{os.path.basename(f)[:11]}_{k}.jpg'
            if not os.path.exists(o):subprocess.run(['ffmpeg','-v','error','-y','-ss',f'{t:.1f}','-i',f,'-frames:v','1','-vf',f'setsar=1,scale={W}:{Hh}','-q:v','5',o])
            if os.path.exists(o): S.paste(Image.open(o),(k*W,r*(Hh+14)+14))
    S.save(A+f'/sheets/v_{s//per+1}.jpg',quality=75)
print(len(fs))
