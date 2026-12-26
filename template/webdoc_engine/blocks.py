"""Dados do vídeo para o motor webdoc: fontes de B-roll, páginas e ajustes. É o arquivo que muda a cada projeto."""

# Plano do vídeo: a animação (A) sai da cena; o B-roll (F) ocupa os VÃOS entre as animações. Nunca os dois na mesma tela.
SRC={}            # letra -> ID do YouTube do arquivo em ../Assets/videos ("<ID> - título.mp4"), ex.: {'U':'vjiR7iUMzZg'}
PEOPLE=set()      # letras com gente em cena -> 1,5x
ALT=[]            # ordem das fontes reservas quando a da dica não tem trecho livre
BAD={}            # letra -> [(início,fim)] em segundos da fonte que NÃO podem ser usados (legenda queimada, webcam, logo de canal, propaganda)
LOWRES_OK={}      # exceções declaradas abaixo de 1080p
LOGO_OK=set()     # nomes que aparecem escritos sem a logo de propósito, embora ela exista na base
# Velocidade padrão dos clipes
SPEED=2.0
# Velocidade dos clipes com pessoas em cena
SPEED_PEOPLE=1.5
MIN_F=2.5         # vão menor que isso vira A-roll
MAX_F=12.0        # clipe mais longo que isso é dividido
# Folga em volta dos clipes, em segundos
PAD=0.0
PAGES=[]          # prints com marca-texto: (âncora, duração, página, [(marca, âncora)])
CUTS=[]           # âncoras em que o B-roll troca de fonte
HINTS=[]          # (âncora, letra, segundo da fonte), escolhidos olhando as folhas (broll_sheets.py)
FIXED=[]          # trechos escolhidos à mão pelo usuário no CapCut: (início, letra, segundo, velocidade)
import json as _j,os as _o
_f=_o.path.join(_o.path.dirname(_o.path.abspath(__file__)),'bad_auto.json')
if _o.path.exists(_f):
    for _k,_v in _j.load(open(_f)).items(): BAD.setdefault(_k,[]).extend(tuple(x) for x in _v)
