#!/usr/bin/env bash
# Troca o áudio de um projeto já montado, sem recriar nada: transcreve, alinha, refaz o plano e valida.
#
# Uso, em animacao/: update_audio.sh [áudio=../pronto.wav]
# As âncoras por frase se ajustam sozinhas. Se um corte removeu a frase de uma âncora, corrija só ela em plan_data.py.
set -euo pipefail

# O caminho do áudio é relativo a quem chamou; resolve antes de mudar de pasta
source_audio="${1:-$(dirname "$0")/../pronto.wav}"
source_audio="$(cd "$(dirname "$source_audio")" && pwd)/$(basename "$source_audio")"
cd "$(dirname "$0")"
audio=src/audio/pronto.wav

cp "$source_audio" "$audio"
if [ -f transcription.json ]; then cp transcription.json transcription_previous.json; fi
MODEL=large-v3 venv/bin/python transcribe.py "$audio" > transcription.log 2>&1
if [ -x venv_align/bin/python ]; then venv_align/bin/python align.py "$audio" >> transcription.log 2>&1; fi
venv/bin/python plan.py 2>&1 | tee plan.log
npx tsc --noEmit
echo "tsc ok"
