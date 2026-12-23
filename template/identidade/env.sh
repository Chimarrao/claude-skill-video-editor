#!/usr/bin/env bash
# Ambiente dos scripts desta pasta: acha o puppeteer-core e o Chrome, no macOS e no Linux. Use com "source".
# Variáveis: PUPPETEER_DIR (pasta com node_modules) e CHROME (executável).

work_dir="${TMPDIR:-/tmp}/idv"
mkdir -p "$work_dir" videos

if [ -z "${PUPPETEER_DIR:-}" ]; then
  for candidate in "$HOME/pp" /tmp/pp; do
    if [ -d "$candidate/node_modules/puppeteer-core" ]; then PUPPETEER_DIR="$candidate"; fi
  done
fi
# Módulos ES não usam NODE_PATH: precisam de um atalho local
if [ ! -e node_modules ]; then ln -s "${PUPPETEER_DIR:?instale o puppeteer-core e aponte PUPPETEER_DIR}/node_modules" node_modules; fi

if [ -z "${CHROME:-}" ]; then
  CHROME="$(find "${PUPPETEER_DIR:-$HOME/pp}" -name chrome-headless-shell -type f 2>/dev/null | head -1)"
  for candidate in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" "$(command -v google-chrome || true)" "$(command -v chromium || true)"; do
    if [ -z "$CHROME" ] && [ -x "$candidate" ]; then CHROME="$candidate"; fi
  done
fi
export CHROME
# Bibliotecas do Chrome instaladas sem root (só no Linux)
if [ -d "$HOME/libs/root/usr/lib/x86_64-linux-gnu" ]; then export LD_LIBRARY_PATH="$HOME/libs/root/usr/lib/x86_64-linux-gnu"; fi
