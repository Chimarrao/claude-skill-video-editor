"""Corte da propaganda (aprendido com o rascunho do usuário, 21/12/2026): a propaganda entra DEPOIS da última palavra antes do silêncio longo,
sem deixar 'som vazio': a voz principal termina 0,7 s depois da última palavra (respiro) e retoma 0,28 s antes da próxima palavra.
O trecho de voz entre PT e RESUME é REMOVIDO; tudo depois de RESUME desloca (duração da propaganda − (RESUME−PT))."""
import json,os,re,unicodedata
H=os.path.dirname(os.path.abspath(__file__))
# configuração do projeto (projeto.json): {"nome","pasta","slug","promo":"anuncio|vps|hospedagem|null","promo_apos":"frase falada logo antes da propaganda"}
assert os.path.exists(H+'/projeto.json'),'falta projeto.json (criar com novo_projeto.sh)'
CFG=json.load(open(H+'/projeto.json'))
NOME=CFG['nome'];SLUG=CFG['slug']
PASTA=os.path.dirname(H)
DRAFT=os.path.expanduser('~/mnt/com.lveditor.draft/'+NOME)
PECA=CFG.get('promo')          # null = vídeo SEM propaganda (cut() devolve um corte depois do fim: nada desloca)
SEM=1e6
PRO=os.path.expanduser('~/mnt/Tecnologia/_patrocinio HostGator/pronto')
PROMO_VIDEO=f'{PRO}/promo_{PECA}_mudo.mp4'
PROMO_AUDIO=PRO+('/audio_anuncio_patrocinador.wav' if PECA=='anuncio' else f'/audio_promo_{PECA}.wav')
PROMO_SFX=f'{PRO}/sfx_promo_{PECA}.wav'
PROMO_EV=os.path.expanduser(f'~/mnt/Tecnologia/_patrocinio HostGator/edicao/{PECA}/animacao/ev.json')
def _n(s):
    s=unicodedata.normalize('NFD',s.lower());return re.sub(r'[^a-z0-9]','',''.join(c for c in s if unicodedata.category(c)!='Mn'))
def approx_frase():
    """Fim (s) da frase 'promo_apos' na transcrição = onde a propaganda entra. Sem frase: 45 s."""
    fr=CFG.get('promo_apos')
    if not fr: return 45.0
    W=words();tk=[_n(w['w']) for w in W];pt=[x for x in (_n(a) for a in fr.split()) if x]
    for i in range(len(tk)-len(pt)+1):
        if tk[i:i+len(pt)]==pt: return W[i+len(pt)-1]['e']+0.01
    raise SystemExit('frase promo_apos não achada na transcrição: '+fr)
TAIL=0.7; LEAD=0.28; MAXTAIL=0.8; MAXLEAD=0.35
def words(): return [x for s in json.load(open(H+'/transcription.json'))['segments'] for x in s['words']]
def cut(approx=None):
    if not PECA: return SEM,SEM,SEM,SEM
    approx=approx_frase() if approx is None else approx
    W=words(); prev=[w for w in W if w['e']<=approx+0.01]; nxt=[w for w in W if w['s']>=approx-0.01]
    last=prev[-1]['e']; nstart=nxt[0]['s']
    pt=round(min(last+TAIL,(last+nstart)/2),2); resume=round(max(nstart-LEAD,pt),2)
    return pt,resume,last,nstart
def dur():
    """Duração da propaganda (0 quando o vídeo não tem)."""
    import subprocess
    return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',PROMO_VIDEO])) if PECA else 0.0
def gate(pt,resume,last,nstart):
    """GATE SILÊNCIO NO CORTE DA PROPAGANDA: voz antes da propaganda não pode sobrar >0,8 s de silêncio; ao retomar, no máx 0,35 s antes da fala."""
    errs=[]
    if pt-last>MAXTAIL+1e-6: errs.append(f'sobra {pt-last:.2f}s de silêncio antes da propaganda (máx {MAXTAIL})')
    if nstart-resume>MAXLEAD+1e-6: errs.append(f'sobra {nstart-resume:.2f}s de silêncio ao retomar a voz (máx {MAXLEAD})')
    return errs
if __name__=='__main__':
    c=cut();print(c,gate(*c))
