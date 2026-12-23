#!/usr/bin/env bash
# Prepara o painel: ambiente Python do backend, dependências e build do front, e Electron.
#
# Uso: setup.sh          depois: run.sh (navegador) ou npm start (janela Electron)
set -euo pipefail
cd "$(dirname "$0")"

echo "== Python (backend)"
if command -v uv >/dev/null; then
  [ -d backend/venv ] || uv venv --python 3.12 backend/venv
  uv pip install --python backend/venv/bin/python -r backend/requirements.txt
else
  [ -d backend/venv ] || python3 -m venv backend/venv
  backend/venv/bin/pip install -r backend/requirements.txt
fi

echo "== Front (React)"
(
  cd frontend
  npm install
  # O esbuild às vezes vem com o binário de outra plataforma; refazer é inofensivo
  npm rebuild esbuild >/dev/null 2>&1 || true
  npm run build
)

echo "== Electron"
npm install
node node_modules/electron/install.js || true
# No macOS, algumas versões do Node baixam o Electron mas não extraem: extrai do cache e registra o caminho
electron=node_modules/electron
if [ "$(uname)" = Darwin ] && [ ! -f "$electron/path.txt" ]; then
  archive="$(find "$HOME/Library/Caches/electron" -name "electron-v*-darwin-*.zip" 2>/dev/null | head -1)"
  if [ -n "$archive" ]; then
    rm -rf "$electron/dist"
    mkdir -p "$electron/dist"
    unzip -q -o "$archive" -d "$electron/dist"
    if [ -f "$electron/dist/electron.d.ts" ]; then mv "$electron/dist/electron.d.ts" "$electron/electron.d.ts"; fi
    printf "Electron.app/Contents/MacOS/Electron" > "$electron/path.txt"
  fi
fi
echo "Pronto. Rodar: bash run.sh (navegador) ou npm start (janela Electron)."
