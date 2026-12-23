#!/usr/bin/env bash
# Liga o backup automático das imagens: uma vez por dia, no horário escolhido.
#
# Uso: install_schedule.sh [hora=13]     liga (ou troca o horário)
#      install_schedule.sh --remove      desliga
# macOS: usa o launchd; se o computador estiver dormindo na hora, roda quando ele acordar. Linux: usa o crontab.
# Pode ser chamado de qualquer pasta. No macOS, roda uma vez na hora para conferir se funciona.
# O resultado de cada execução fica em ~/Library/Logs/skill-backup.log (no Linux, ~/.skill-backup.log).
set -euo pipefail

folder="$(cd "$(dirname "$0")" && pwd)"
script="$folder/backup_assets.py"
label="com.skill.assets-backup"
option="${1:-13}"
python="$(command -v python3)"

if [ "$(uname)" = "Darwin" ]; then
  file="$HOME/Library/LaunchAgents/$label.plist"
  log="$HOME/Library/Logs/skill-backup.log"
  launchctl bootout "gui/$(id -u)" "$file" 2>/dev/null || true
  if [ "$option" = "--remove" ]; then
    rm -f "$file"
    echo "backup automático desligado"
    exit 0
  fi
  mkdir -p "$(dirname "$file")"
  cat > "$file" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key><array><string>$python</string><string>$script</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>$option</integer><key>Minute</key><integer>10</integer></dict>
  <key>StandardOutPath</key><string>$log</string>
  <key>StandardErrorPath</key><string>$log</string>
</dict></plist>
PLIST
  launchctl bootstrap "gui/$(id -u)" "$file"
  # roda uma vez já: se o macOS pedir licença para ler a pasta, o aviso aparece agora, e não às ${option}h10
  : > "$log"
  launchctl kickstart "gui/$(id -u)/$label"
  echo "testando o backup agora (se o macOS pedir acesso à pasta, permita)..."
  for _ in $(seq 60); do
    if grep -qE "enviados|Error|!!|faltam B2|sumiu" "$log"; then break; fi
    sleep 2
  done
  cat "$log"
  if ! grep -q "^enviados" "$log"; then
    echo "o teste do backup não terminou bem: veja $log" >&2
    exit 1
  fi
else
  log="$HOME/.skill-backup.log"
  others="$(crontab -l 2>/dev/null | grep -v "$script" || true)"
  if [ "$option" = "--remove" ]; then
    printf '%s\n' "$others" | crontab -
    echo "backup automático desligado"
    exit 0
  fi
  printf '%s\n10 %s * * * "%s" "%s" >> "%s" 2>&1\n' "$others" "$option" "$python" "$script" "$log" | crontab -
fi
echo "backup automático ligado: todo dia às ${option}h10 (resultado em $log)"
