#!/usr/bin/env bash
# Envia o branch atual ao remoto origin. Uso: scripts/git_push.sh
# Só faz git push. Não adiciona, não commita, não baixa e não troca de branch.
set -euo pipefail
cd "$(dirname "$0")/.."

branch="$(git branch --show-current)"
if [ -z "$branch" ]; then
  echo "Não há um branch atual para enviar." >&2
  exit 1
fi

export GIT_TERMINAL_PROMPT=0
set +e
output="$(git push origin "$branch" 2>&1)"
code=$?
set -e
# uma URL com usuário ou token não vai para o log
printf '%s\n' "$output" | sed -E 's#(://)[^/@ ]+@#\1#g'
if [ "$code" -eq 0 ]; then
  echo "Enviado: branch ${branch}."
  exit 0
fi
if printf '%s\n' "$output" | grep -qi -e authentication -e 'could not read Username' -e 'terminal prompts disabled' -e 'Permission denied' -e 'Invalid username or token' -e '403'; then
  echo "Não consegui entrar no GitHub. No terminal, rode uma vez: git push"
  echo "Assim as credenciais ficam salvas, e o botão passa a funcionar."
elif printf '%s\n' "$output" | grep -qi -e rejected -e 'fetch first' -e 'non-fast-forward'; then
  echo "O GitHub tem commits que ainda não estão neste Mac. No terminal, rode: git pull"
  echo "Confira o resultado e use o botão de novo."
else
  echo "O envio não foi feito. A mensagem acima diz o motivo."
fi
exit "$code"
