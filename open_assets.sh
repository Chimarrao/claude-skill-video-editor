#!/usr/bin/env bash
# Abre ou atualiza o banco de assets (SQLite; as imagens ficam em images/private/bank/).
#
# Uso: open_assets.sh                              abre o sqlite3 (ex.: SELECT name, width FROM assets LIMIT 5;)
#      open_assets.sh sync [pasta...]              grava imagens novas
#      open_assets.sh list [filtro]                lista
#      open_assets.sh export 'logo_win%' [pasta]   copia para uma pasta
set -euo pipefail
skill="$(cd "$(dirname "$0")" && pwd)"

# Python: o indicado em ANIMATION_PY, o do projeto atual, ou o do sistema
python=python3
for candidate in "${ANIMATION_PY:-}" "$skill/venv/bin/python" "$PWD/venv/bin/python"; do
  if [ -n "$candidate" ] && [ -x "$candidate" ]; then
    python="$candidate"
    break
  fi
done
if [ $# -eq 0 ]; then set -- open; fi
exec "$python" "$skill/scripts/assets_db.py" "$@"
