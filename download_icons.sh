#!/usr/bin/env bash
# Baixa ícones 3D do Fluent Emoji (licença MIT, PNG transparente).
#
# Uso: download_icons.sh <pasta> "Camera with flash" "Locked" ...     -> <pasta>/camera_with_flash.png
# Pessoas e gestos têm variantes ("Man technologist"): se o ícone simples não existe, tenta a variante padrão.
set -uo pipefail

folder="${1:?pasta de destino}"
shift
mkdir -p "$folder"
base="https://raw.githubusercontent.com/microsoft/fluentui-emoji/main/assets"

# Baixa uma URL para um arquivo; falha se o servidor não responder 200
download() { curl -fsSL -o "$2" "$1"; }

failures=0
for name in "$@"; do
  file="$(printf '%s' "$name" | tr '[:upper:] ' '[:lower:]_')"
  encoded="${name// /%20}"
  target="$folder/$file.png"
  if download "$base/$encoded/3D/${file}_3d.png" "$target" 2>/dev/null ||
    download "$base/$encoded/Default/3D/${file}_3d_default.png" "$target" 2>/dev/null; then
    echo "ok      $name"
  else
    echo "falhou  $name"
    failures=$((failures + 1))
  fi
done
[ "$failures" -eq 0 ]
