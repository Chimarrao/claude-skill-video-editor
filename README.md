# animacao-narracao — skill de edição de vídeo para o Claude Code

Uma **skill de edição de vídeo completa**: a partir de uma narração (`.wav`) e de uma pasta com vídeos/imagens de apoio, ela **transcreve, planeja, anima, escolhe o B-roll, renderiza o overlay e monta o projeto no CapCut** (e, se pedido, no Kdenlive) — tudo sincronizado com a fala e validado por testes automáticos.

> As regras, os padrões visuais e os aprendizados estão em **`SKILL.md`** (é o arquivo que o Claude Code carrega). Este README explica o que a skill faz e como instalar.

## O que ela faz (pipeline)

| Etapa | O que acontece | Onde |
|---|---|---|
| 1. Transcrição | `faster-whisper` (large-v3) com vocabulário do tema + **alinhamento forçado** palavra a palavra (wav2vec2, ~30 ms) | `template/transcribe.py`, `template/align.py` |
| 2. Plano | Você (ou o Claude) escreve `plan_data.py`; o motor resolve âncoras por frase falada, valida proporção, sobreposição, zonas proibidas e sincronia | `template/plan.py` |
| 3. Animações | Motion Canvas (TypeScript): grafos/árvores, logos, fotos, estatísticas, comparativos, linhas do tempo, listas curtas, menus de lista (explorador ou terminal `ls`) | `template/src/` |
| 4. B-roll | Análise de vídeos (cortes, movimento, OCR, CLIP, rostos), folhas de contato, escolha de trechos limpos, proxies de prévia | `scripts/broll/` |
| 5. Render | Overlay `.mov` ProRes 4444 com transparência (1080p ou 4K), com barra de progresso | `scripts/render.mjs`, `scripts/render_slices.sh` (em trechos, resiste a queda do Chrome), `scripts/progress.py` |
| 6. Montagem | Projeto novo no CapCut: preenchimento → B-roll (com buracos) → overlay recortado → narração (+ música, avatar, vinhetas via pacote de marca privado) | `scripts/capcut/` |
| 6b. Kdenlive | Opcional, desligado por padrão: o rascunho do CapCut vira um projeto do Kdenlive com as mesmas trilhas, cortes, velocidades e legendas | `scripts/kdenlive/` |
| 6c. Motor webdoc | Animação em HTML + GSAP, B-roll e páginas com marca-texto em blocos alternados | `template/webdoc_engine/` |
| 6d. Prévia e ajustes | MP4 leve do projeto do CapCut, troca de um pedaço num projeto já editado (com cópia e desfazer) e sugestões a partir do que o usuário mudou | `scripts/preview/`, `scripts/capcut/replace_piece.py`, `scripts/capcut/learn_from_edits.py` |
| 6e. Shorts | Sugere trechos do vídeo longo e monta um projeto novo do CapCut em pé, com título e legenda | `scripts/shorts/` |
| 6f. Busca de B-roll | Lê a narração, vê o que falta e lista candidatos em 1080p no YouTube | `scripts/broll/search_broll.py` |
| 6g. Limpeza da narração | Encurta pausas sem perda. Avulso: não faz parte da montagem | `scripts/audio/clean_narration.py` |
| 7. Testes | Regras estáticas, "teste dos testes" (mutações), overlay alpha por render de fatia, rótulos × fala, clipes sem pessoas, montagem do CapCut | `scripts/tests/` |
| 7b. Controle de qualidade | **Quality gates**: plano (ritmo, setas, imagens, janelas vazias), frames reais do render compostos sobre o B-roll com folhas de contato, folhas dos clipes, testes do motor | `scripts/quality/`, `scripts/tests/test_engine_geometry.py` |
| 7c. Biblioteca de imagens | Colheita da Wikipédia/Commons de **431 assuntos** (versões do Windows/Mac/Android, distros Linux, BSD, apps, empresas, pessoas, hardware) com várias proporções por assunto, catálogo com fonte/licença e busca | `scripts/images/`, `database/image_catalog.json` |
| 7e. Tipo Webdoc com rounds | Comparativo A × B em estilo ringue/versus: cartela de round, duelo com foco, selo de vencedor, barras de dados, cartas de perfil + resumo, placar final | `template/src/lib/rounds.tsx`, `scripts/tests/test_rounds.py`, `examples/plan_data_template_webdoc_rounds.py` |
| 7d. Tipo NEWS (só cortes) | "faça o news NN": funde o áudio tratado no vídeo bruto (GCC-PHAT, loudnorm), transcreve, decide os cortes (regravação, falso começo, comando, explicação refeita, pausas, início/fim) com revisão do agente, gera projeto CapCut de UMA trilha, prévia `PRONTO_auto.mp4` e `cortes.md`; validação de sincronia/corte limpo/repetido/perdido/tela; calibração contra cortes reais | `scripts/news/`, `scripts/tests/test_news.py` |
| 9. Painel admin | App local (Electron + React + FastAPI, **porta 9123**, login `admin`/`admin`) para administrar imagens (incluindo similares), assuntos de coleta, banco, skills, projetos e tarefas. O painel só faz push; commit continua no terminal | `admin/` |
| 8. Memória | Banco SQLite de logos/ícones/variações de lista; transcrições e vídeos ficam só no banco local | `database/`, `scripts/assets_db.py` |

Tipos de vídeo suportados: **Lista sem B-roll · Webdoc sem B-roll · Lista de argumentos sem B-roll · Lista com B-roll · Webdoc com B-roll**, mais um catálogo de **14 estilos de lista** (pódio, terminal `ls`, metrô, tier list…).

## Painel admin (porta 9123)

Painel local no estilo laravel-admin para administrar a skill: biblioteca de imagens (buscar, filtrar, enviar, baixar por URL, editar, renomear, excluir, lote, duplicatas, similares), assuntos de coleta, banco de dados (inclui console SQL só de leitura), skills (editor de código com histórico, diff e leitura de Markdown), projetos de vídeo, tarefas com log ao vivo, usuários, auditoria e configurações. O painel só faz push; commit continua no terminal.

```bash
cd admin
bash setup.sh   # uma vez: venv Python, dependências, build do front e Electron
bash run.sh     # servidor em http://127.0.0.1:9123  (login padrão: admin / admin)
npm start       # ou a janela Electron
```

Roda só em `127.0.0.1`, sem comando livre (só tarefas pré-definidas) e grava nos mesmos arquivos que os scripts usam. Detalhes em [`admin/README.md`](admin/README.md); teste: `admin/backend/venv/bin/python scripts/tests/test_admin_api.py`.

## Instalar

```bash
# 1) copie a pasta para o diretório de skills do Claude Code
mkdir -p ~/.claude/skills && cp -R animacao-narracao ~/.claude/skills/
cd ~/.claude/skills/animacao-narracao

# 2) confira e instale os requisitos (macOS com Homebrew, ou Linux com apt)
scripts/check_install.sh              # só verifica (✅/❌)
scripts/check_install.sh --install   # instala o que faltar, perguntando antes
scripts/check_install.sh --project    # (dentro de animacao/) prepara venvs, node_modules e puppeteer do projeto

# 3) banco de assets (logos/ícones/variações, sem dados pessoais)
cp database/assets.publico.db database/assets.db
```

Depois, no Claude Code, peça: *"crie as animações e o projeto do CapCut para este áudio"* — a skill pergunta o tipo de vídeo e segue o fluxo de ponta a ponta.

## Configurar para o seu canal

As preferências ficam em **`config.json`**, na raiz da skill, com um comentário (`_ajuda`) em cada grupo:

| Grupo | O que muda |
|---|---|
| `visual` | cores, fundo (quadriculado, cor lisa ou imagem), avatar (imagem, nome, canto, tamanho, forma, anel, movimento) e fontes |
| `broll` | velocidade normal e com pessoas, menor e maior clipe |
| `montagem` | pacote de marca, música, vinheta final, propaganda, créditos e Kdenlive |

- **Fonte**: aponte um arquivo (`.woff2`, `.ttf`, `.otf`) ou o nome de uma fonte instalada no computador que renderiza.
- Cada vídeo novo recebe uma cópia em `animacao/config.json`. Mudar o da skill vale para os próximos; mudar a cópia vale só para aquele vídeo.
- `python3 scripts/common/channel_config.py` confere o arquivo e aponta opção errada, valor fora do limite ou arquivo que não existe.
- As cores, o fundo, o avatar e as fontes valem no motor webdoc. As opções de montagem valem nos dois motores, menos os tempos da vinheta e da propaganda no Motion Canvas, que são do `plan_data.py`.
- Chaves e senhas ficam no `.env`, nunca no `config.json`.

## Requisitos

- **Node 18+** (Motion Canvas 3.17, Vite 4), **Python 3.12** via `uv`, **ffmpeg/ffprobe**, **Google Chrome** (render e capturas por puppeteer).
- Transcrição: `faster-whisper` (large-v3) + alinhador forçado `wav2vec2` (venv separado `venv_align`, torch 2.2, numpy<2).
- Análise de B-roll: `tesseract` (OCR), `opencv-python-headless<4.11`, CLIP (via `transformers`).
- **macOS e Linux.** O CapCut só existe no macOS; no Linux, use a exportação para o Kdenlive (23.04 ou mais novo).
- Opcional: **CapCut para Mac** (o gerador escreve o draft em `~/Movies/CapCut/User Data/Projects/com.lveditor.draft`), `yt-dlp` para baixar B-roll da internet.

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `SKILL.md` | instruções e regras da skill |
| `template/` | projeto Motion Canvas base + `plan.py` (motor de plano/sincronia) |
| `scripts/` | transcrição, B-roll, CapCut, testes, banco (`assets_db.py`), requisitos (`check_install.sh`), publicação (`publish.sh`) |
| `examples/` | modelos de `plan_data.py` e código das 14 variações de lista |
| `images/public/` | logos, fotos e ícones por empresa, produto e versão, com variações, e `catalog.json` (origem, licença e autor) |
| `images/private/` | **ignorada pelo git**: banco local de imagens |
| `assets/` | marca (avatar e fundos; o de 20 min **não** vai para o repositório) e efeitos sonoros |
| `tests/` | suíte de testes (pytest) |
| `admin/` | painel local (Electron + React + FastAPI, porta 9123): administra imagens, assuntos, banco, skills, projetos e tarefas. O painel só faz push; commit continua no terminal — ver `admin/README.md` |
| `database/` | `assets.publico.db` (SQLite só com referências às imagens públicas) e `image_catalog.json` (fonte, licença e proporção das imagens colhidas) |
| `references/` | aprendizados de edições reais |
| `private/` | **ignorado pelo git**: pacote de marca do CapCut, assets de vídeos específicos |

## Pacote de marca (privado)
Música de fundo, avatar no canto, propaganda e vinheta final entram no CapCut a partir de um pacote extraído de um projeto seu (`scripts/capcut/extract_brand_pack.py`), guardado em `private/` e **nunca versionado**. Veja `SKILL.md`.

## Fundo dos vídeos
O fundo padrão é `assets/brand/background_tux.png`. O vídeo de 20 minutos feito dele (`background_tux_20min.mp4`) não vai para o repositório: é criado sozinho na primeira montagem.

## Serviços externos
Copie `.env.example` para `.env` e preencha só o que for usar. O `.env` nunca vai para o git.

- **Groq** (`GROQ_API_KEY`): transcreve em segundos. Sem a chave, ou quando os créditos do dia acabam, a transcrição é feita no próprio computador.
- **Backblaze B2** (`B2_KEY_ID`, `B2_APPLICATION_KEY`, `B2_LIMIT_GB`): backup do que não vai para o git (`images/private`, `private` e o banco). `scripts/backup/backup_assets.py` envia o que mudou e apaga de lá o que foi apagado aqui, sem passar do limite; `scripts/backup/install_schedule.sh` faz isso rodar todo dia.

## Testes
```bash
pip install pytest numpy pillow scipy opencv-python-headless
bash scripts/run_tests.sh           # tudo que roda sem um projeto de vídeo
scripts/quality/run_gates.sh       # todos os gates de um projeto (rodar em animacao/)
```
A suíte cria a própria mídia com o ffmpeg. O que depende de um programa ausente (tesseract, melt, FastAPI) é pulado, e o resumo mostra quantos foram.
Os testes de `scripts/tests/` que precisam de um projeto pronto rodam dentro de `animacao/`, pelo `run_gates.sh`.

O teste de ponta a ponta monta um vídeo pequeno inteiro, do zero ao projeto do CapCut, trocando o `config.json` no caminho. Demora uns 10 minutos e só roda quando pedido, com o CapCut fechado: `E2E=1 scripts/run_tests.sh -n 0 -k end_to_end`.

## Imagens
```bash
scripts/images/image_catalog.py find windows 10            # variações
scripts/images/image_catalog.py pick debian --use header   # qual seria usada num título
scripts/images/image_catalog.py add logo.png logos/empresa/icon_blue
scripts/images/image_catalog.py check                      # reprova menor que 500 px, ausente ou fora do catálogo
```

## Observações
- Logos e fotos de terceiros pertencem aos respectivos donos; use conforme a licença ou o uso justo.
- `scripts/publish.sh "mensagem"` confere as imagens, atualiza o banco público e faz o commit. O push só acontece com `--push`.
