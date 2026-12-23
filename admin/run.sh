#!/usr/bin/env bash
# Sobe o painel na porta 9123 (login inicial: admin / admin). Compila o front quando ele mudou.
#
# Uso: run.sh            ADMIN_PORT=9200 run.sh  para outra porta
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d backend/venv ]; then
  echo "Rode antes: bash setup.sh" >&2
  exit 1
fi
if [ ! -f frontend/dist/index.html ] || [ -n "$(find frontend/src -newer frontend/dist/index.html -print -quit)" ]; then
  (cd frontend && npm run build)
fi
export ADMIN_PORT="${ADMIN_PORT:-9123}"
echo "Painel em http://127.0.0.1:$ADMIN_PORT"
cd backend
exec venv/bin/python -m app.main
