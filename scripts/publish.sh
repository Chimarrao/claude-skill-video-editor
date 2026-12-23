#!/usr/bin/env bash
# Faz o commit das alterações da skill. O push é SEMPRE do usuário (regra dele): só acontece com --push.
#
# Uso: scripts/publish.sh "mensagem curta" [--push]
#
# Regras da mensagem: uma linha só, sem corpo, dizendo o que mudou de forma genérica
# (sem nome de vídeo, de canal ou de patrocinador).
set -euo pipefail

# Raiz da skill, para o script funcionar de qualquer pasta
cd "$(dirname "$0")/.."

message="${1:-}"
if [ -z "$message" ]; then
  echo "uso: scripts/publish.sh \"mensagem curta\" [--push]" >&2
  exit 1
fi

# Gate do catálogo: imagem pequena ou fora do índice não entra no repositório
python3 scripts/images/image_catalog.py check
# Banco público atualizado (só as linhas de images/public)
python3 scripts/build_public_db.py

git add -A
if git diff --cached --quiet; then
  echo "publish: nada a commitar"
  exit 0
fi
git commit -q -m "$message"
echo "publish: commit feito ($(git log --oneline -1))"

if [ "${2:-}" = "--push" ]; then
  git push origin "$(git branch --show-current)"
else
  echo "publish: falta o push (é com você): git push"
fi
