# Painel da skill (Electron + React + Python/FastAPI)

Painel local, estilo laravel-admin, para administrar a skill `animacao-narracao`: biblioteca de imagens, assuntos de coleta, banco de dados,
skills (editor com histórico), projetos de vídeo, tarefas com log ao vivo, Git/publicação, usuários, auditoria e configurações.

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
| Biblioteca de imagens | grade/tabela, busca e filtros (tipo, qualidade, licença, nonfree, "vai ao GitHub", assunto, sem arquivo), detalhe com edição de metadados, enviar (arrastar), baixar por URL, renomear, excluir, ações em lote (qualidade, assunto, tag, licença, ZIP), duplicatas (sha1) e conferência catálogo × disco |
| Biblioteca de vídeos | vídeos de stock: onde cada um está (Mac, Telegram), espaço usado, seleção em lote, enviar, baixar, conferir e apagar do Mac (só com backup confirmado); com o painel aberto, os vídeos que a skill pede são baixados sozinhos |
| Assuntos de coleta | edita `scripts/images/subjects.py` (com backup), colhe assuntos (tarefa), busca de jogos na Steam |
| Banco de dados | visão geral/consistência, transcrições, vídeos referenciados, variações de lista, console SQL **somente leitura**, sync/público/curadoria, sincronizar com o Backblaze (a tarefa "Ligar o backup diário" agenda para todo dia) |
| Skills | árvore de arquivos, editor (⌘S, backup a cada salvamento, histórico com diff), busca, seções do SKILL.md |
| Projetos de vídeo | acha `*/animacao/plan_data.py`: duração, B-roll %, gates, render, linha do tempo das janelas, logs, abrir no Finder |
| Tarefas | presets seguros (colher, steam, curadoria, sync, banco público, testes, commit, publicar) com log ao vivo e cancelar |
| Git | estado, arquivos alterados + diff, histórico, tamanho do repositório; commit/publicar só admin e com confirmação |
| Usuários · Auditoria · Configurações | papéis admin/editor/leitura; toda ação que altera algo fica em `data/audit.jsonl` |

## Segurança e regras
- Roda só em `127.0.0.1`. Token HMAC (12 h). Senhas com PBKDF2. Estado em `admin/data/` (fora do git).
- Nenhum comando livre: só os presets de `backend/app/jobs.py`. Caminhos de arquivo são travados dentro da skill (anti `../`).
- Excluir imagem remove arquivo, catálogo, banco e cópia pública; excluir arquivo de skill guarda cópia em `data/backups/_excluidos`.
- O banco público (GitHub) só recebe logos livres e ok (`scripts/build_public_db.py`).
