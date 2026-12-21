#!/usr/bin/env python3
"""Busca logos candidatas no Wikimedia Commons e baixa PNG (largura 600) para conferência.
Uso: buscar_logo_commons.py <saida_dir> "<consulta 1>" ["<consulta 2>" ...] [--n 3]
Gera <saida_dir>/<slug>_<k>.png + <slug>_<k>.txt (título/URL da página). Depois confira em folha de contato (fundo branco E escuro)
e só então copie a boa para engine/assets/logos/<nome>.png e para o banco (./open_assets.sh sync). Logo oficial/atual, só o símbolo (sem wordmark)."""
import sys,os,re,json,time,urllib.parse,urllib.request
UA={'User-Agent':'Mozilla/5.0 (claude logo fetch; skill animacao-narracao)'}
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=40).read()
def main():
    a=sys.argv[1:];n=3
    if '--n' in a: i=a.index('--n');n=int(a[i+1]);del a[i:i+2]
    out,qs=a[0],a[1:];os.makedirs(out,exist_ok=True)
    for q in qs:
        slug=re.sub(r'\W+','_',q.lower()).strip('_')[:40]
        time.sleep(3)
        u='https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode({'action':'query','format':'json','generator':'search','gsrsearch':q,'gsrnamespace':6,'gsrlimit':n,'prop':'imageinfo','iiprop':'url|size|mime','iiurlwidth':600})
        try: d=json.loads(get(u))
        except Exception as e: print('ERRO',q,e);continue
        pages=sorted(d.get('query',{}).get('pages',{}).values(),key=lambda p:p.get('index',0))
        for k,p in enumerate(pages):
            ii=p['imageinfo'][0];src=ii.get('thumburl') or ii['url']
            time.sleep(2.5)
            try: b=get(src)
            except Exception as e: print('falhou',p['title'],e);continue
            fn=f'{out}/{slug}_{k}.png';open(fn,'wb').write(b);open(f'{out}/{slug}_{k}.txt','w').write(p['title']+'\n'+ii['descriptionurl']+'\n')
            print(fn,'<-',p['title'])
main()
