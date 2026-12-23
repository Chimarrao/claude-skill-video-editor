#!/usr/bin/env bash
# Confere se o computador tem o que a skill precisa, no macOS (Homebrew) e no Linux (apt).
#
# Uso: check_install.sh             só confere
#      check_install.sh --install   pergunta e instala o que falta
#      check_install.sh --project   confere também o projeto atual (rode dentro de animacao/)
# Sai com erro se faltar algo obrigatório.
set -u

install=0
project=0
for argument in "$@"; do
  case "$argument" in
    --install) install=1 ;;
    --project) project=1 ;;
    *) echo "opção desconhecida: $argument" >&2 && exit 2 ;;
  esac
done
caller="$PWD"
skill="$(cd "$(dirname "$0")/.." && pwd)"
missing=0
optional_missing=0

ok() { printf "  ✅ %-22s %s\n" "$1" "$2"; }
nok() { printf "  ❌ %-22s %s\n" "$1" "$2"; }

# Pergunta antes de instalar; sem --install responde sempre "não"
ask() {
  [ "$install" = 1 ] || return 1
  local answer
  read -r -p "     instalar '$1'? [s/N] " answer
  [ "$answer" = s ] || [ "$answer" = S ]
}

# Mostra o item que falta, conta e instala se o usuário aceitar: nome, comando de instalação, 1 = obrigatório
report_missing() {
  nok "$1" "instalar: $2"
  if ask "$1" && bash -c "$2"; then
    ok "$1" "instalado"
  elif [ "$3" = 1 ]; then
    missing=1
  else
    optional_missing=1
  fi
}

# Confere um comando: nome, comando, instalação, 1 = obrigatório
require() {
  if command -v "$2" >/dev/null 2>&1; then
    ok "$1" "$("$2" --version 2>&1 | head -1 | cut -c1-60)"
  else
    report_missing "$1" "$3" "$4"
  fi
}

# Confere uma pasta ou arquivo: nome, caminho, instalação, 1 = obrigatório
require_path() {
  if [ -e "$2" ]; then ok "$1" "$2"; else report_missing "$1" "$3" "$4"; fi
}

if [ "$(uname)" = Darwin ]; then
  system=macos
  # Comando que instala um pacote: nome no Homebrew, nome no apt
  package() { echo "brew install $1"; }
  require "Homebrew" brew "veja https://brew.sh" 0
else
  system=linux
  package() { echo "sudo apt-get install -y ${2:-$1}"; }
fi

echo "== Obrigatórios ($system)"
require "uv (Python)" uv "curl -LsSf https://astral.sh/uv/install.sh | sh" 1
require "Node 18+" node "$(package node "nodejs npm")" 1
require "npm" npm "$(package node npm)" 1
# O ffmpeg só aceita -version, com um traço
for tool in ffmpeg ffprobe; do
  if command -v "$tool" >/dev/null; then ok "$tool" "$("$tool" -version | head -1 | cut -c1-60)"; else report_missing "$tool" "$(package ffmpeg)" 1; fi
done
require "Python 3" python3 "$(package python python3)" 1
if [ "$system" = macos ]; then
  require_path "Google Chrome" "/Applications/Google Chrome.app" "brew install --cask google-chrome" 1
else
  chrome="$(command -v google-chrome || command -v chromium || command -v chromium-browser || true)"
  require_path "Chrome ou Chromium" "${chrome:-/nao-encontrado}" "$(package chromium)" 1
fi

echo "== Opcionais"
require "tesseract (OCR)" tesseract "$(package "tesseract tesseract-lang" "tesseract-ocr tesseract-ocr-por")" 0
require "yt-dlp" yt-dlp "uv tool install yt-dlp" 0
require "sqlite3" sqlite3 "$(package sqlite sqlite3)" 0
require "shellcheck" shellcheck "$(package shellcheck)" 0
if [ "$system" = macos ]; then
  require_path "CapCut" "/Applications/CapCut.app" "veja https://www.capcut.com" 0
else
  # O CapCut não existe para Linux: lá o destino é o Kdenlive
  require "Kdenlive" kdenlive "$(package kdenlive)" 0
fi

echo "== Banco de assets"
require_path "database/assets.db" "$skill/database/assets.db" "cp '$skill/database/assets.publico.db' '$skill/database/assets.db'" 0

if [ "$project" = 1 ]; then
  echo "== Projeto atual ($(basename "$(dirname "$caller")"))"
  cd "$caller" || exit 1
  if [ ! -f package.json ]; then
    nok "package.json" "rode dentro da pasta animacao/ do projeto"
    exit 1
  fi
  require_path "node_modules" node_modules "npm install --no-audit --no-fund && npm run postinstall" 1
  require_path "venv (transcrição)" venv/bin/python \
    "uv venv --python 3.12 venv && uv pip install --python venv/bin/python faster-whisper pillow onnxruntime 'opencv-python-headless<4.11'" 1
  require_path "venv_align (alinhador)" venv_align/bin/python \
    "uv venv --python 3.12 venv_align && uv pip install --python venv_align/bin/python torch torchaudio soundfile 'numpy<2' 'transformers<4.50' pillow 'opencv-python-headless<4.11'" 1
  require_path "puppeteer-core" /tmp/pp/node_modules/puppeteer-core "mkdir -p /tmp/pp && cd /tmp/pp && npm i puppeteer-core" 1
fi

echo
if [ "$missing" = 0 ]; then echo "Tudo o que é obrigatório está instalado."; else echo "Faltam itens obrigatórios (❌). Rode com --install."; fi
if [ "$optional_missing" = 1 ]; then echo "(os opcionais ausentes não impedem o uso básico)"; fi
exit "$missing"
