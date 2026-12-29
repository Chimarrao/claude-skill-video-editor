# Painel da skill (Electron + React + Python/FastAPI)

Painel local, estilo laravel-admin, para administrar a skill `animacao-narracao`: biblioteca de imagens, assuntos de coleta, banco de dados,
skills (editor de código, com Markdown ao lado e histórico), projetos de vídeo, tarefas com log ao vivo, backups, usuários, auditoria e configurações. O painel só faz push; commit continua no terminal.

- **Porta:** `9123` · **login padrão:** `admin` / `admin` (o painel avisa para trocar a senha)
- **Back:** `backend/` (FastAPI, Python 3.12) · **Front:** `frontend/` (React + Vite) · **Casca:** `electron/main.js`

## Instalar e rodar
```bash
cd admin
bash setup.sh        # venv Python + dependências + build do front + Electron (uma vez)
bash run.sh          # servidor em http://127.0.0.1:9123  (abra no navegador)
npm start            # OU: janela Electron (sobe o servidor sozinho se não estiver rodando)
```
Desenvolvimento do front com recarga: `npm run dev` (porta 5173, proxy para a 9123). Depois `npm run build`.

## O que cada tela faz
| Tela | Funções |
|---|---|
| Dashboard | números gerais, armazenamento, git, atividade recente |
| Biblioteca de imagens | grade ou lista com detalhes, tamanho das miniaturas, carregamento conforme a rolagem, busca e filtros (tipo, qualidade, licença, nonfree, "vai ao GitHub", assunto, sem arquivo), detalhe com edição de metadados, enviar (arrastar), baixar por URL, renomear, excluir, ações em lote (qualidade, assunto, tag, licença, ZIP), duplicatas (sha1), similares (outro tamanho, compressão ou corte, com rigor) e conferência catálogo × disco. A última exclusão pode ser desfeita |
| Biblioteca de vídeos | vídeos de stock: onde cada um está (Mac, Telegram), espaço usado, seleção em lote, enviar, baixar, conferir e apagar do Mac (só com backup confirmado); durante o envio, progresso por vídeo e do lote (bytes, velocidade e tempo restante); com o painel aberto, os vídeos que a skill pede são baixados sozinhos |
| Assuntos de coleta | edita `scripts/images/subjects.py` (com backup), colhe assuntos (tarefa), busca de jogos na Steam |
| Banco de dados | visão geral/consistência, transcrições, vídeos referenciados, variações de lista, console SQL **somente leitura**, sync/público/curadoria |
| Skills | árvore de arquivos, editor de código (numeração, busca, ⌘S, backup a cada salvamento, histórico com diff; no Markdown: leitura, lado a lado e índice), busca, seções do SKILL.md |
| Projetos de vídeo | acha `*/animacao/plan_data.py`: duração, B-roll %, gates, render, linha do tempo das janelas, logs, abrir no Finder |
| Tarefas | presets seguros (colher, steam, curadoria, similares, sync, banco público, backups, push, testes) com log ao vivo e cancelar |
| Backups | Backblaze (imagens): espaço usado, última execução, conferir, sincronizar e agendar; Telegram (vídeos): o que falta enviar, teste, envio com progresso e conferência; GitHub: branch, commits que faltam e push (só administrador; o commit continua no terminal) |
| Usuários · Auditoria · Configurações | papéis admin/editor/leitura; toda ação que altera algo fica em `data/audit.jsonl` |

## Segurança e regras
- Roda só em `127.0.0.1`. Token HMAC (12 h). Senhas com PBKDF2. Estado em `admin/data/` (fora do git).
- Nenhum comando livre: só os presets de `backend/app/jobs.py`. Caminhos de arquivo são travados dentro da skill (anti `../`).
- Excluir imagem remove arquivo, catálogo, banco e cópia pública, e guarda uma cópia em `data/backups/_excluidos` (o botão Desfazer traz a última de volta). Excluir arquivo de skill também guarda cópia nessa pasta.
- O banco público (GitHub) só recebe logos livres e ok (`scripts/build_public_db.py`).
