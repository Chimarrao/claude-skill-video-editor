#!/usr/bin/env bash
# Cria a pasta animacao/ de um vídeo, completa e pronta para rodar. Nada é copiado de outro vídeo.
#
# Uso: new_project.sh "<pasta do vídeo>" <Slug> [promo] ["frase falada logo antes da propaganda"]
#   Slug    nome sem espaços, usado nos arquivos gerados (ex.: UbuntuDebian)
#   promo   vps, anuncio, hospedagem ou nenhuma (padrão)
#
# Rodar de novo num projeto existente só completa o que falta; nunca sobrescreve.
set -euo pipefail

template_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
skill_dir="$(cd "$template_dir/../.." && pwd)"

if [ $# -lt 2 ]; then
  echo "uso: new_project.sh \"<pasta do vídeo>\" <Slug> [promo] [\"frase antes da propaganda\"]" >&2
  exit 1
fi
video_dir="$1"
slug="$2"
promo="${3:-nenhuma}"
phrase="${4:-}"

[ -d "$video_dir" ] || { echo "pasta não existe: $video_dir" >&2; exit 1; }
video_dir="$(cd "$video_dir" && pwd)"
project_dir="$video_dir/animacao"

# Copia um arquivo só se o destino ainda não existe
copy_if_missing() {
  if [ -f "$1" ] && [ ! -e "$2" ]; then
    cp "$1" "$2"
  fi
}

mkdir -p "$project_dir"/{sheets,chunks,ov,pages} "$project_dir"/engine/assets/{logos,sfx,fonts,js,img} "$video_dir/Assets/videos"

# Código do motor
for file in "$template_dir"/*.py "$template_dir"/*.sh "$template_dir"/claude.png; do
  name="$(basename "$file")"
  [ "$name" = "new_project.sh" ] || copy_if_missing "$file" "$project_dir/$name"
done
for file in "$template_dir"/pages/*; do
  copy_if_missing "$file" "$project_dir/pages/$(basename "$file")"
done
for file in "$template_dir"/engine/*; do
  case "$(basename "$file")" in
    scene_body_exemplo_* | scene.js) ;; # exemplos ficam só na skill
    *) copy_if_missing "$file" "$project_dir/engine/$(basename "$file")" ;;
  esac
done

# Fontes, gsap e avatar vêm do motor; sons vêm da skill. As logos entram depois, só as que a cena usar (sync_images.py)
for folder in fonts js img; do
  for file in "$template_dir/engine/assets/$folder"/*; do
    copy_if_missing "$file" "$project_dir/engine/assets/$folder/$(basename "$file")"
  done
done
for file in "$skill_dir"/assets/sfx/*.wav; do
  copy_if_missing "$file" "$project_dir/engine/assets/sfx/$(basename "$file")"
done

# Preferências do canal: a cópia deixa o vídeo a salvo de mudanças futuras no config.json da skill
copy_if_missing "$skill_dir/config.json" "$project_dir/config.json"
copy_if_missing "$template_dir/scene_body_inicial.js" "$project_dir/engine/scene_body.js"
if [ ! -f "$project_dir/anchors.txt" ]; then
  echo "# nome=frase exata da narração, NA ORDEM em que é falada" > "$project_dir/anchors.txt"
fi
if [ ! -f "$project_dir/projeto.json" ]; then
  # Python escapa aspas e acentos corretamente no JSON
  python3 - "$project_dir/projeto.json" "$(basename "$video_dir")" "$slug" "$promo" "$phrase" <<'PYTHON'
import json
import sys

path, name, slug, promo, phrase = sys.argv[1:]
config = {"nome": name, "slug": slug, "promo": None if promo == "nenhuma" else promo, "promo_apos": phrase or None}
with open(path, "w", encoding="utf8") as handle:
    json.dump(config, handle, ensure_ascii=False, indent=1)
PYTHON
fi

# Confere as peças sem as quais nada roda
missing=0
for file in engine/assets/js/gsap.min.js engine/assets/fonts/inter-latin-800-normal.woff2 engine/assets/img/avatar.png \
  engine/assets/img/logo_tux.png engine/assets/sfx/pop.wav engine/scene_head.js engine/scene_data.js engine/stage.html transcribe.py projeto.json; do
  if [ ! -s "$project_dir/$file" ]; then
    echo "FALTA $file" >&2
    missing=1
  fi
done
[ "$missing" = 0 ] || exit 1
(cd "$project_dir" && PYTHONDONTWRITEBYTECODE=1 python3 style.py)
echo "projeto pronto: $project_dir"
