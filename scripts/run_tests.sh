#!/usr/bin/env bash
# Roda todos os testes da skill, de qualquer pasta. Na primeira vez, prepara um Python só para eles em tests/venv.
#
# Uso: run_tests.sh [opções do pytest]      por exemplo: run_tests.sh -k video
# Precisa do ffmpeg. O Python do sistema não é alterado.
set -euo pipefail

cd "$(dirname "$0")/.."
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
python="tests/venv/bin/python"

if ! "$python" -c "import cv2, numpy, PIL, pytest, xdist" 2>/dev/null; then
  # as bibliotecas de imagem demoram a sair para as versões novas do Python: a 3.12 tem todas
  base="$(command -v python3.12 || command -v python3)"
  for folder in /opt/homebrew/opt/python@3.12/bin /usr/local/opt/python@3.12/bin; do
    if [ -x "$folder/python3.12" ]; then base="$folder/python3.12"; fi
  done
  echo "preparando o Python dos testes ($base)..."
  "$base" -m venv tests/venv
  "$python" -m pip install --quiet --upgrade pip
  "$python" -m pip install --quiet pytest pytest-xdist numpy pillow "opencv-python-headless<4.11"
fi
exec "$python" -m pytest tests -q -n 4 "$@"
