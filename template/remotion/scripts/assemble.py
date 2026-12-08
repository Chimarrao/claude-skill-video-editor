# Monta as 25 partes do overlay a partir de output/rm/seg_*.mov (rode dentro de animacao/); `counts` = duração (frames) de cada part_K do rascunho atual; ajustar por projeto.
import os,re,glob,subprocess,sys
A=os.getcwd(); D=os.path.expanduser("~/mnt/com.lveditor.draft/MacOS no Linux/media")
R=A+"/output/rm"; out=A+"/output/newparts2"; FILL=out+"/filler.mov"; FPS=30
counts=[541,540]+[720]*11+[840,720,600,660]+[780]*7+[854]   # = partes do rascunho atual (narração)
assert len(counts)==25 and sum(counts)==18135,sum(counts)
segs=[]
for f in sorted(glob.glob(R+"/seg_*.mov.done")):
    m=re.search(r"seg_(\d+)_(\d+)\.mov",f); segs.append((int(m[1]),int(m[2]),f[:-5]))
def src(fr):
    for a,b,f in segs:
        if a<=fr<=b: return f,fr-a
    return None,None
def npk(f): return int(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-count_packets","-show_entries","stream=nb_read_packets","-of","csv=p=0",f]).decode().strip())
g=0
for k,n in enumerate(counts):
    g0,g1=g,g+n; g=g1
    if os.path.exists(f"{out}/part_{k}.done"): continue
    runs=[]  # (file, ini, fim_exclusivo)
    for fr in range(g0,g1):
        f,o=src(fr)
        if f is None: f,o=FILL,0
        if runs and runs[-1][0]==f and (f==FILL or runs[-1][2]==o) and runs[-1][2]-runs[-1][1]<(990 if f==FILL else 10**6):
            runs[-1][2]=(runs[-1][2]+1) if f==FILL else o+1
        else: runs.append([f,o,o+1])
    with open(f"{out}/l{k}.txt","w") as fh:
        for f,a,b in runs: fh.write(f"file '{f}'\ninpoint {a/FPS+0.0002 if a>0 else 0:.6f}\noutpoint {(b-0.5)/FPS:.6f}\n")
    o=f"{out}/part_{k}.mov"
    subprocess.run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",f"{out}/l{k}.txt","-c","copy","-an",o],check=True)
    n2=npk(o); print(k,len(runs),n2,n,flush=True)
    assert n2==n,(k,n2,n)
    open(f"{out}/part_{k}.done","w").close()
