# webdoc_engine — motor de animação "A-roll Linux + B-roll 2x + prints com marca-texto" (extraído do vídeo LiberNT)

Aprendido com o feedback do LiberNT (10/12/2026). Regras que o motor força (gates):
1. B-roll SEMPRE a 2x (`SPEED=2.0` em blocks.py); nenhum trecho de fonte repetido (build.py avisa "REPETE").
2. Blocos alternados A (animação sobre o A-roll Linux do kit), F (B-roll, só pílula de rótulo) e P (print de página tela cheia com marca-texto
   amarelo animado). Blocos de ~10–15 s no máximo; `build.py` imprime o maior bloco. Cobertura de B-roll por bom senso (não à risca 2/3).
3. Animação só em blocos A (`fitA` em scene.js desloca ≤6 s ou descarta; `window.DROP` lista o que foi perdido — rodar `engine/check.mjs`).
4. Fundo e avatar = os do KIT (`template/identidade/stage_src.html`): nunca reimplementar à mão. Avatar vai em loop alpha separado
   (`ravatar.mjs`), o do pacote de marca é removido por `postprocess_draft.py`.
5. Whoosh só em entradas de página e carimbos grandes (≤ ~12 no vídeo); demais SFX pop/tick/hit; SFX em trilha separada, volume baixo.
6. Legendas NÃO fazem parte do overlay; ficam em trilha de texto nativa do CapCut (o usuário edita). `postprocess_draft.py` reinjeta as dele
   (extraídas do Timelines/<id>/draft_info.json do rascunho anterior para `legendas_usuario.json`). Formato de legenda nativa na skill: pendente (pós-LiberNT).
7. Prints: `pages/shots.mjs` captura 1920×1080 + retângulos de marca por frase do DOM; não usar páginas com anúncios nem 403.
8. Rascunho: o CapCut lê `Timelines/<id>/draft_info.json`; para refazer, mover a pasta antiga para fora e tirar a entrada de root_meta_info.json.
Fluxo: anchors → blocks.py (PLAN) → build.py → engine/check.mjs → run_win.sh (repetir até completar; ~100 s/janela pesada) → ravatar.mjs, bgshot.mjs
(+filler 600 s), ev.mjs (+SFX) → mkspec.py → precopy_media.py → build_draft.py → postprocess_draft.py.
