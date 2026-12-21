# Patrocínio HostGator — regra fixa (canal "Review sem mimimi", definida pelo usuário em 21/12/2026)

Peças em `Tecnologia/_patrocinio HostGator/pronto/` (assets oficiais em `.../assets/`):
- A) `audio_promo_vps.wav` (45,9 s) + promo VPS montada (custom promo: vídeo mudo 1920x1080 30 fps + este áudio)
- B) `audio_promo_hospedagem.wav` (37,5 s) + promo Hospedagem montada
- C) `audio_mencao_vps.wav` (12,0 s) — começa com "Antes de começar..."
- D) `audio_mencao_hospedagem.wav` (12,7 s) — começa com "Antes de começar..."
- E) `audio_anuncio_patrocinador.wav` (43,6 s) — "Mas antes de continuarmos com o vídeo, tem uma novidade... o canal agora tem um patrocinador... segue o vídeo."

## Onde usar
1. "LMDE vs Linux Mint" (21/12, 1º vídeo com patrocínio): só E, no slot PROMO_AFTER (depois do gancho/intro, no máx. ~1–2 min), como custom promo,
   visual de "novidade no canal" + logo oficial HostGator + "link na descrição e no comentário fixado". Nenhuma outra peça.
2. Série de servidores ("Ubuntu ou Debian no Servidor" 23/12, "5 Coisas Para Rodar Num Servidor", "Docker Explicado", e qualquer vídeo futuro de
   servidor/VPS/self-hosting): A (promo VPS completa) no PROMO_AFTER.
3. Vídeos de Linux "normais" (comparativos de distro, novidades, reviews, dicas de desktop): C (menção curta VPS) logo depois do gancho/intro e antes do
   conteúdo. Sem montagem grande: só logo oficial HostGator + "link na descrição" por ~12 s sobre o fundo A-roll padrão.
4. Hospedagem (B e D): AINDA NÃO USAR, até o usuário avisar que copiou os links de afiliado da Hospedagem. Depois: B em vídeos sobre sites/WordPress/web/
   iniciante que quer site; D pode alternar com C nos vídeos de Linux normais.
5. "Distros Que Prometem Mudar o Linux em 2027" (26/12): NENHUMA peça falada (patrocínio só na descrição/comentário fixado).

## Gates (conferir antes de entregar o rascunho)
- No máximo UMA peça de patrocínio por vídeo.
- Nunca no começo absoluto (antes do gancho) nem no final.
- Durante a promo o avatar some e a música continua (padrão da custom promo).
- Logo e banner sempre os oficiais da pasta assets/; se faltar, deixar espaço reservado e avisar — NUNCA desenhar/inventar o logo.
- Nunca escrever link na tela; só "link na descrição e no comentário fixado" e "link de parceria".
- Na fala/tela, só o que está na página da oferta: sem preço em destaque, sem "acesso root", sem lista de sistemas operacionais.
- Descrição e comentário fixado: quem faz é o chat de roteiros (o editor não gera).
- Webdoc (mkspec.py -> build_draft.py): o spec precisa levar brand.promo_t + brand.custom_promo para o slot existir (spec_from_plan.py já faz).

## Atualização 21/12/2026 (ajustes do usuário no LMDE)
- O avatar (bolinha) FICA durante a propaganda (contínuo 0→final); a regra antiga "some na propaganda" caiu.
- Corte da propaganda: PT = fim da última palavra + 0,7 s; RESUME = início da próxima palavra − 0,28 s (sem "som vazio"). Gate em promo.py.
- Os "hit" do SFX vão numa trilha separada ("SFX hits").
- B-roll: mínimo 1080p (gate_qualidade_broll.py); 4K→1080 com converter_para_1080.sh; nunca ampliar 720p; baixar com baixar_1080.sh.
