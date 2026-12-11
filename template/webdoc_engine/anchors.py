import json,re,unicodedata,sys
def norm(s):
    s=unicodedata.normalize('NFD',s.lower());s=''.join(c for c in s if unicodedata.category(c)!='Mn')
    return re.sub(r'[^a-z0-9]','',s)
def load_words(path='transcription.json'):
    d=json.load(open(path));return [x for s in d['segments'] for x in s['words']]
ANCH=[l.split('=',1) for l in open('anchors.txt',encoding='utf8').read().strip().splitlines() if l.strip() and not l.startswith('#')]
def resolve():
    W=load_words();toks=[norm(w['w']) for w in W];out={};pos=0;miss=[]
    for name,ph in ANCH:
        pt=[norm(x) for x in ph.split()];pt=[p for p in pt if p]
        found=None
        for i in range(pos,len(toks)-len(pt)+1):
            if toks[i:i+len(pt)]==pt: found=i;break
        if found is None: miss.append((name,ph));continue
        out[name]=round(W[found]['s'],2);pos=found
    return out,miss,W
if __name__=='__main__':
    o,m,W=resolve()
    for k,v in o.items(): print(f'{k:12s} {int(v//60)}:{v%60:05.2f}')
    print('MISS',m)
