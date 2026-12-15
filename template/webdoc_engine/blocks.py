# Plano do LiberNT: P (print com marca-texto) fixos + dicas de B-roll. Os blocos A (animação) saem da cena (engine/scene.js, via IV)
# e o B-roll (F, sempre 2x) ocupa os VÃOS entre cenas — animação e B-roll nunca se sobrepõem.
SRC={'Z':'MN3gutdJ_-I','W':'2lpluSPeQ_0','B':'BAqYTApBoJg','R':'RB7zgjs5t-c','N':'CwAMIQeo8NI','G':'gR4ToUnKxYo','X':'XrH5WlXvitY','M':'o42n2hHKxCk'}
ALT=[]   # chaves de SRC longas: usadas quando a fonte indicada no HINT nao tem trecho livre
SPEED=2.0
PEOPLE=set()   # chaves de SRC com PESSOAS REAIS em cena: rodam a SPEED_PEOPLE (1.5x), não 2x (regra do usuário 14/12/2026)
SPEED_PEOPLE=1.5
MIN_F=2.5      # vão mínimo (s) para virar B-roll; menores são absorvidos pela animação
MAX_F=12.0     # clipe de B-roll máximo (s)
PAD=0.0
# (anchor, duração, página, marcas[(índice, 'anchor+off')])
PAGES=[('a_hoje',6.0,'p_home',[(0,'a_hoje+.6')]),
 ('a_90',5.0,'p_wikint',[(0,'a_90+.5')]),
 ('a_quem',5.5,'p_about_nt',[(1,'a_quem+1.0')]),
 ('a_arm',5.0,'p_about_plat',[(0,'a_arm+.8')]),
 ('a_kern2',3.8,'p_kernel',[(0,'a_kern2+.6')]),
 ('a_ntfs',3.0,'p_about_comp',[(1,'a_ntfs+.5')]),
 ('a_sala',6.0,'p_about_clean',[(0,'a_sala+.8'),(1,'a_sala+2.6')])]
# dicas de B-roll: a partir do anchor, usa a fonte (src, segundo inicial); vãos seguintes continuam dali (sem repetir trecho)
HINTS=[('a_linux','Z',0),('a_proj','B',390),('a_hoje+6','Z',75),('a_recriar','Z',100),('a_dist+15.4','G',2),('a_react','W',126),('a_30','Z',60),
 ('a_alpha+7.9','W',175),('a_nolink','W',45),('a_visual','Z',400),('a_winget','Z',285),('a_wsl','R',0),('a_132','W',405),('a_dev','B',560),
 ('a_ia','B',600),('a_perm+8','B',640),('a_divide','Z',440),('a_desc','B',700),('a_krn+9.8','B',720),('a_prel','B',780),('a_itc','Z',200),('a_itc+12','Z',210),('a_wccf','Z',480),('a_nunca','B',900)]
