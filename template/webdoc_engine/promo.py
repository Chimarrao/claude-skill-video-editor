"""Corte da propaganda (aprendido com o rascunho do usuário, 21/12/2026): a propaganda entra DEPOIS da última palavra antes do silêncio longo,
sem deixar 'som vazio': a voz principal termina 0,7 s depois da última palavra (respiro) e retoma 0,28 s antes da próxima palavra.
O trecho de voz entre PT e RESUME é REMOVIDO; tudo depois de RESUME desloca (duração da propaganda − (RESUME−PT))."""
import json,os
H=os.path.dirname(os.path.abspath(__file__))
TAIL=0.7; LEAD=0.28; MAXTAIL=0.8; MAXLEAD=0.35
def words(): return [x for s in json.load(open(H+'/transcription.json'))['segments'] for x in s['words']]
def cut(approx=45.0):
    W=words(); prev=[w for w in W if w['e']<=approx+0.01]; nxt=[w for w in W if w['s']>=approx-0.01]
    last=prev[-1]['e']; nstart=nxt[0]['s']
    pt=round(min(last+TAIL,(last+nstart)/2),2); resume=round(max(nstart-LEAD,pt),2)
    return pt,resume,last,nstart
def gate(pt,resume,last,nstart):
    """GATE SILÊNCIO NO CORTE DA PROPAGANDA: voz antes da propaganda não pode sobrar >0,8 s de silêncio; ao retomar, no máx 0,35 s antes da fala."""
    errs=[]
    if pt-last>MAXTAIL+1e-6: errs.append(f'sobra {pt-last:.2f}s de silêncio antes da propaganda (máx {MAXTAIL})')
    if nstart-resume>MAXLEAD+1e-6: errs.append(f'sobra {nstart-resume:.2f}s de silêncio ao retomar a voz (máx {MAXLEAD})')
    return errs
if __name__=='__main__':
    c=cut();print(c,gate(*c))
