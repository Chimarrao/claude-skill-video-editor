#!/usr/bin/env bash
# Prepara o painel: venv Python (FastAPI), dependências do front (React), build do front e Electron.
# Uso: bash setup.sh        (depois: bash run.sh  ou  npm start para a janela Electron)
set -e
cd "$(dirname "$0")"
echo "== Python (backend)"
command -v uv >/dev/null && { [ -d backend/venv ] || uv venv --python 3.12 backend/venv; uv pip install --python backend/venv/bin/python -r backend/requirements.txt; } || { [ -d backend/venv ] || python3 -m venv backend/venv; backend/venv/bin/pip install -r backend/requirements.txt; }
echo "== Front (React)"
(cd frontend && npm install && npm rebuild esbuild >/dev/null 2>&1 || true && npm run build)
echo "== Electron"
npm install && (node node_modules/electron/install.js || true)
# Em alguns Node (ex.: v26) o install.js do Electron baixa o zip mas não extrai: extrai à mão do cache e escreve path.txt
if [ ! -f node_modules/electron/path.txt ]; then
  Z=$(find ~/Library/Caches/electron -name "electron-v*-darwin-*.zip" 2>/dev/null | head -1)
  if [ -n "$Z" ]; then
    rm -rf node_modules/electron/dist && mkdir -p node_modules/electron/dist && unzip -q -o "$Z" -d node_modules/electron/dist
    [ -f node_modules/electron/dist/electron.d.ts ] && mv node_modules/electron/dist/electron.d.ts node_modules/electron/electron.d.ts
    printf "Electron.app/Contents/MacOS/Electron" > node_modules/electron/path.txt
  fi
fi
echo "Pronto. Rodar: bash run.sh (navegador em http://127.0.0.1:9123)  ou  npm start (janela Electron)."
