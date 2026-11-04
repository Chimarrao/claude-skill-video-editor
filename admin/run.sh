#!/usr/bin/env bash
# Sobe o painel na porta 9123 (login padrão: admin / admin). Se o front não estiver compilado, compila antes.
cd "$(dirname "$0")"
[ -d backend/venv ] || { echo "Rode antes: bash setup.sh"; exit 1; }
[ -f frontend/dist/index.html ] || (cd frontend && npm run build)
export ADMIN_PORT="${ADMIN_PORT:-9123}"
echo "Painel em http://127.0.0.1:$ADMIN_PORT  (admin / admin)"
cd backend && exec venv/bin/python -m app.main
