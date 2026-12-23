#!/usr/bin/env bash
# News, passo 2: transcreve e alinha o arquivo já fundido.
#
# Uso: transcribe_news.sh "<pasta do episódio>" "<arquivo fundido .mov>" ["nomes, siglas e empresas da notícia"]
# Saída em <pasta>/work/: transcription.json (tempos alinhados), transcription_raw.json e transcription.txt.
# Python: PY_WHISPER (com faster-whisper) e PY_ALIGN (com torch e transformers). Sem eles, procura venv e venv_align num projeto.
set -euo pipefail

episode="$(cd "${1:?pasta do episódio}" && pwd)"
merged="$(cd "$(dirname "${2:?arquivo fundido}")" && pwd)/$(basename "$2")"
vocabulary="${3:-}"
skill="$(cd "$(dirname "$0")/../.." && pwd)"

# Python do primeiro ambiente com o nome dado, nos projetos vizinhos
find_python() {
  local python
  while IFS= read -r python; do
    if [ -x "$python" ]; then
      echo "$python"
      return
    fi
  done < <(find "$skill/../../../" -maxdepth 6 -path "*/$1/bin/python" 2>/dev/null)
}

PY_WHISPER="${PY_WHISPER:-$(find_python venv)}"
PY_ALIGN="${PY_ALIGN:-$(find_python venv_align)}"
if [ -z "$PY_WHISPER" ] || [ -z "$PY_ALIGN" ]; then
  echo "faltam os ambientes venv e venv_align: rode scripts/check_install.sh --project num projeto" >&2
  exit 2
fi

mkdir -p "$episode/work"
cd "$episode/work"
if [ -n "$vocabulary" ]; then
  echo "$vocabulary" > vocabulary.txt
elif [ ! -f vocabulary.txt ]; then
  # Sem vocabulário, usa o tema da pasta ("05 - Tema" -> "Tema")
  basename "$episode" | sed 's/^[0-9]* - //' > vocabulary.txt
fi

echo "[transcrição] $(date +%T) $merged"
MODEL=large-v3 nice -n 5 "$PY_WHISPER" "$skill/template/transcribe.py" "$merged" | tail -3
echo "[alinhamento] $(date +%T)"
if [ -f transcription.json ]; then cp transcription.json transcription_raw.json; fi
nice -n 5 "$PY_ALIGN" "$skill/template/align.py" "$merged" | tail -3
echo "[fim] $(date +%T)"
