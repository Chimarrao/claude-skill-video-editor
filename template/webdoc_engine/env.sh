#!/usr/bin/env bash
# Ambiente comum dos scripts do motor (usar com `source`): acha node, puppeteer-core e Chrome no macOS e no Linux.
#
# Variáveis que o usuário pode definir antes: CHROME, NODE_PATH, CAPCUT_DRAFTS_DIR.

# Para com uma mensagem e um código de saída (1 = corrigir algo, 2 = faltou tempo, rodar de novo)
stop() {
  echo "PAROU: $1"
  exit "${2:-1}"
}

# Primeiro caminho existente da lista, ou nada
first_existing() {
  local candidate
  for candidate in "$@"; do
    if [ -e "$candidate" ]; then
      echo "$candidate"
      return 0
    fi
  done
  return 0
}

# Duração de um arquivo em segundos inteiros (0 se não existe ou está quebrado)
seconds_of() {
  local duration
  duration=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$1" 2>/dev/null) || duration=0
  echo "${duration%%.*}"
}

# Resumo do conteúdo de vários arquivos (o macOS não tem sha1sum)
digest_of() {
  cat "$@" | python3 -c "import hashlib, sys; print(hashlib.sha1(sys.stdin.buffer.read()).hexdigest())"
}

# Pasta com o puppeteer-core já instalado (npm install --prefix ~/pp puppeteer-core)
# Um NODE_PATH já definido só vale se tiver o puppeteer-core
if [ ! -d "${NODE_PATH:-/nao-existe}/puppeteer-core" ]; then
  puppeteer=$(first_existing "$HOME/pp/node_modules/puppeteer-core" "/tmp/pp/node_modules/puppeteer-core")
  if [ -n "$puppeteer" ]; then NODE_PATH=$(dirname "$puppeteer"); fi
fi
export NODE_PATH

# Chrome: o headless baixado, o instalado no macOS ou o do Linux
if [ -z "${CHROME:-}" ]; then
  CHROME=$(find "$HOME/pp/browsers" -name chrome-headless-shell -type f 2>/dev/null | head -1)
fi
if [ -z "$CHROME" ]; then
  CHROME=$(first_existing "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" /usr/bin/google-chrome /usr/bin/chromium /usr/bin/chromium-browser)
fi
export CHROME

# Bibliotecas do Chrome instaladas sem root (só na máquina virtual)
local_libraries="$HOME/libs/root/usr/lib/x86_64-linux-gnu"
if [ -d "$local_libraries" ]; then
  export LD_LIBRARY_PATH="$local_libraries${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi
