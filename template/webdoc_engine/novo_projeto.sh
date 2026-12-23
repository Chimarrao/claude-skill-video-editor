#!/bin/bash
# Cria a pasta animacao/ de um vídeo, completa e pronta para rodar (código, fontes, ícones, logos, sons). Nada é copiado de outro vídeo.
# Uso: novo_projeto.sh "<pasta do vídeo>" <Slug> [promo: vps|anuncio|hospedagem|nenhuma] ["frase falada logo antes da propaganda"]
# Rodar de novo num projeto que já existe só completa o que falta (nunca sobrescreve). Para atualizar as logos: --logos
set -e
T="$(cd "$(dirname "$0")" && pwd)"; SK="$(cd "$T/../.." && pwd)"
V="${1:?pasta do vídeo}"; SLUG="${2:?slug sem espaços, ex.: UbuntuDebian}"; PROMO="${3:-nenhuma}"; FRASE="${4:-}"
[ -d "$V" ] || { echo "pasta não existe: $V"; exit 1; }
A="$V/animacao"; mkdir -p "$A/engine/assets/logos" "$A/engine/assets/sfx" "$A/sheets" "$A/chunks" "$A/ov" "$A/pages" "$V/Assets/videos"
for f in "$T"/*.py "$T"/*.sh "$T"/claude.png; do b=$(basename "$f"); [ "$b" = novo_projeto.sh ] || cp -n "$f" "$A/$b" 2>/dev/null || true; done
cp -n "$T"/pages/* "$A/pages/" 2>/dev/null || true
for f in "$T"/engine/*; do b=$(basename "$f"); case "$b" in scene_body_exemplo_*|scene.js|assets) ;; *) cp -n "$f" "$A/engine/$b" 2>/dev/null || true;; esac; done
cp -rn "$T/engine/assets/." "$A/engine/assets/" 2>/dev/null || true
cp -n "$SK/assets/sfx/"*.wav "$A/engine/assets/sfx/" 2>/dev/null || true
FLAG=-n; [ "${!#}" = --logos ] && FLAG=-f
cp $FLAG "$SK"/assets/logos/* "$SK"/assets/icones/* "$SK"/assets/fotos/* "$A/engine/assets/logos/" 2>/dev/null || true
[ -f "$A/projeto.json" ] || python3 - "$A/projeto.json" "$(basename "$V")" "$SLUG" "$PROMO" "$FRASE" <<'PY'
import json,sys
f,nome,slug,promo,frase=sys.argv[1:]
json.dump({'nome':nome,'slug':slug,'promo':None if promo=='nenhuma' else promo,'promo_apos':frase or None},open(f,'w'),ensure_ascii=False,indent=1)
PY
[ -f "$A/engine/scene_body.js" ] || cp "$T/scene_body_inicial.js" "$A/engine/scene_body.js"
[ -f "$A/anchors.txt" ] || printf '# nome=frase exata da narração, NA ORDEM em que é falada\n' > "$A/anchors.txt"
python3 "$A/medir_logos.py"
falta=0; for f in engine/assets/js/gsap.min.js engine/assets/fonts/inter-latin-800-normal.woff2 engine/assets/img/avatar.png engine/assets/img/logo_tux.png engine/assets/sfx/pop.wav engine/assets/logos/debian.png engine/scene_head.js tr.py projeto.json; do [ -s "$A/$f" ] || { echo "FALTA $f"; falta=1; }; done
[ $falta = 0 ] && echo "projeto pronto: $A"; exit $falta
