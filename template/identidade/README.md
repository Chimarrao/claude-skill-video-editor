# Identidade visual do canal (estilo A "Sysadmin" + carimbos/faixa do B)
Kit de movimento determinístico (GSAP) para os tipos de edição 1 a 4 (o 5, News, fica de fora).
- `stage_src.html`: estilos A/B/C, blocos avatar/progress/chapterCard/lowerThird/callout/chips/nextTeaser; cenas reel, nomes, versus, caption, end (v1-4), bg (v1-4). `%WORDS%` = JSON de palavras (assets/caption_words.json).
- `render.mjs <estilo> <cena> <saida.mp4> [v]`: puppeteer-core + ffmpeg; gera `<saida>_sfx.wav` (stem separado) e mistura só na prévia.
- `run.sh <estilo> <cena> [v]` renderiza uma cena; `render_parts.sh <v> <modo> [s]` renderiza o fundo em partes paralelas; `sheet.sh` faz a folha de contato; `env.sh` acha o Chrome e o puppeteer. Frames de fundo em /tmp/idv/frames. Render às vezes dá "Target closed": rodar de novo, uma cena por vez.
- `assets/sfx` (SFX base, baixos) e `assets/sig` (assinaturas sonoras de amostra).
Referência viva: pasta `_identidade_visual` do canal (index.html).
