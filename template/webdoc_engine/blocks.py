"""Dados do vídeo para o motor webdoc: fontes de B-roll, páginas e ajustes. É o arquivo que muda a cada projeto."""

# Plano do vídeo: a animação (A) sai da cena; o B-roll (F) ocupa os VÃOS entre as animações. Nunca os dois na mesma tela.
SRC={}            # letra -> ID do YouTube do arquivo em ../Assets/videos ("<ID> - título.mp4"), ex.: {'U':'vjiR7iUMzZg'}
PEOPLE=set()      # letras com gente em cena -> 1,5x
ALT=[]            # ordem das fontes reservas quando a da dica não tem trecho livre
BAD={}            # letra -> [(início,fim)] em segundos da fonte que NÃO podem ser usados (legenda queimada, webcam, logo de canal, propaganda)
LOWRES_OK={}      # exceções declaradas abaixo de 1080p
WATERMARK_OK=set() # letras com desenho parado no canto que não é marca de canal (placar do jogo, ícone da área de trabalho)
STOCK_OK=set()    # âncoras em que clipe de banco repetido ou em sequência foi escolhido de propósito (raro)
LOGO_OK=set()     # nomes que aparecem escritos sem a logo de propósito, embora ela exista na base
# Velocidade e duração vêm do config.json; para trocar só neste vídeo, mude o animacao/config.json
import project as _p
_b=_p.channel_config()['broll']
SPEED=_b['velocidade']                    # velocidade padrão dos clipes
SPEED_PEOPLE=_b['velocidade_com_pessoas'] # clipes com pessoas em cena
MIN_F=_b['clipe_minimo']                  # vão menor que isso vira A-roll
MAX_F=_b['clipe_maximo']                  # clipe mais longo que isso é dividido
# Folga em volta dos clipes, em segundos
PAD=0.0
PAGES=[]          # prints com marca-texto: (âncora, duração, página, [(marca, âncora)])
CUTS=[]           # âncoras em que o B-roll troca de fonte
TRANSITIONS=[]    # onde a cena muda por um motivo: (âncora, 'bloco' | 'comparacao' | 'terminal' | 'item'); print entra sozinho, o resto é corte seco
HINTS=[]          # (âncora, letra, segundo da fonte[, velocidade]), escolhidos olhando as folhas (broll_sheets.py); sem gente e sem tela: 1.5 ou 1.2
FIXED=[]          # trechos escolhidos à mão pelo usuário no CapCut: (início, letra, segundo, velocidade)
import json as _j,os as _o
_f=_o.path.join(_o.path.dirname(_o.path.abspath(__file__)),'bad_auto.json')
if _o.path.exists(_f):
    for _k,_v in _j.load(open(_f)).items(): BAD.setdefault(_k,[]).extend(tuple(x) for x in _v)
