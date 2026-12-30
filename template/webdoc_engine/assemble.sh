#!/usr/bin/env bash
# Monta o vídeo inteiro, etapa por etapa, até o rascunho do editor. Retomável: rodar de novo até "PRONTO".
#
# Uso: assemble.sh [segundos por chamada=150]
# Saída: 0 = pronto · 1 = um gate reprovou, corrigir · 2 = faltou tempo, rodar de novo
#
# Variáveis:
#   STOP_AT_SPEC=1       para na receita (capcut_spec.json), sem criar rascunho
#   EXPORT_KDENLIVE=1    além do CapCut, grava o projeto do Kdenlive (0 ou 1 vale mais que o config.json)
#   KDENLIVE_PATH_MAP    "pasta daqui=pasta de lá", para abrir o projeto em outro computador (idem)
set -uo pipefail
cd "$(dirname "$0")" || exit 1
source ./env.sh

budget="${1:-150}"
started=$SECONDS

# Segundos que ainda restam nesta chamada
remaining() { echo $((budget - SECONDS + started)); }
# Só segue se houver tempo para a etapa
need_time() { [ "$(remaining)" -gt "$1" ] || stop "acabou o tempo desta chamada (rode de novo)" 2; }
# True se o alvo não existe ou é mais velho que alguma das fontes
outdated() {
  local target="$1" source
  shift
  [ -e "$target" ] || return 0
  for source in "$@"; do
    if [ "$source" -nt "$target" ]; then return 0; fi
  done
  return 1
}
# Valor de uma expressão Python com os módulos do projeto
ask_python() { python3 -c "import project, promo; $1"; }
count_windows() { find ov -maxdepth 1 -name 'w[0-9]*.mov' ! -name '*.tmp.mov' 2>/dev/null | wc -l | tr -d ' '; }

slug=$(ask_python "print(project.load_config()['slug'])") || stop "projeto.json"
name=$(ask_python "print(project.load_config()['nome'])")
skill=$(ask_python "print(project.skill_root())") || stop "skill não encontrada"
mkdir -p ov

# 1. Transcrição
python3 transcribe.py $(($(remaining) > 40 ? $(remaining) - 30 : 10))
case $? in 0) ;; 2) stop "transcrição incompleta" 2 ;; *) stop "transcrição" ;; esac

# 2. Visual do config.json; cena = motor + corpo do vídeo; só regrava se mudou, para não invalidar o resto
python3 style.py || stop "visual do config.json"
cat engine/scene_head.js engine/scene_data.js engine/scene_body.js > engine/scene.next.js
if ! cmp -s engine/scene.next.js engine/scene.js; then cp engine/scene.next.js engine/scene.js; fi
rm -f engine/scene.next.js
node --check engine/scene.js || stop "erro de sintaxe na cena"

# 3. Plano: animações, vãos e B-roll
if outdated .plan_ok engine/scene.js engine/estilo.js blocks.py anchors.txt transcription.json bad_auto.json config.json; then
  need_time 30
  rm -f .plan_ok
  python3 build.py || stop "build.py"
  python3 gate_stock_use.py || stop "clipe de banco repetido, em sequência ou sem motivo: mostrar o que a fala diz, com animação ou tela (ou STOCK_OK/STOCK_WHY no blocks.py)"
  touch .plan_ok
fi

# 4. Gates da cena
if outdated .check_ok .plan_ok engine/check.mjs; then
  need_time 60
  rm -f .check_ok
  node engine/check.mjs > check.log 2>&1 || { cat check.log; stop "gates da cena"; }
  touch .check_ok
fi

# 5. Texto queimado no B-roll: parte automática e revisão visual
need_time 30
python3 gate_burned_text.py $(($(remaining) - 25)) > gate_texto.log
result=$?
if [ $result != 0 ]; then
  cat gate_texto.log
  [ $result = 2 ] && stop "conferência do B-roll incompleta" 2
  stop "texto queimado no B-roll (--apply, ou ocr_ok.json depois de olhar)"
fi
unseen=$(python3 -c "import gate_burned_text as gate; print(*gate.unreviewed_clips())")
if [ -n "$unseen" ]; then
  python3 gate_burned_text.py --sheets
  python3 gate_subject.py $(($(remaining) > 30 ? $(remaining) - 20 : 5))
  stop "OLHAR as folhas acima (clipes $unseen) e depois: python3 gate_burned_text.py --approve all"
fi

# 5b. Resolução real, clipe parado, barra na borda e marca d'água: cada conferência só de novo se o plano mudou
if outdated .resolution_ok .plan_ok blocks.py gate_real_resolution.py; then
  need_time 60
  python3 gate_real_resolution.py $(($(remaining) - 20))
  case $? in
    0) touch .resolution_ok ;;
    2) stop "conferência da resolução real incompleta" 2 ;;
    *) stop "B-roll ampliado de resolução menor: trocar a fonte (ou LOWRES_OK, com o motivo)" ;;
  esac
fi
if outdated .static_ok .plan_ok blocks.py gate_static_clips.py; then
  need_time 75
  python3 gate_static_clips.py || stop "B-roll parado: trocar o trecho (ou STATIC_OK no blocks.py, depois de olhar)"
  touch .static_ok
fi
if outdated .edges_ok .plan_ok blocks.py gate_edge_strips.py; then
  need_time 90
  python3 gate_edge_strips.py || stop "faixa na borda do B-roll: gate_edge_strips.py --fix (ou EDGE_OK, depois de olhar)"
  touch .edges_ok
fi
if outdated .watermark_ok .plan_ok blocks.py gate_watermark.py; then
  need_time 40
  python3 gate_watermark.py $(($(remaining) - 25))
  case $? in
    0) ;;
    2) stop "conferência de marca d'água incompleta" 2 ;;
    *) stop "marca d'água no B-roll: trocar a fonte (ou WATERMARK_OK no blocks.py, depois de olhar a folha)" ;;
  esac
  touch .watermark_ok
  # Só aviso: trecho que já saiu em outro vídeo do canal
  python3 gate_reused_broll.py
fi

# 6. Janelas da animação: refaz todas se a cena, os tempos ou os prints mudaram
shopt -s nullglob
page_images=(pages/*.png)
shopt -u nullglob
scene_digest=$(digest_of engine/scene.js engine/data.js engine/stage.html engine/logos_medidas.js engine/estilo_cena.txt "${page_images[@]}")
if [ "$(cat ov/.cena 2>/dev/null)" != "$scene_digest" ]; then
  mkdir -p ov/_velhas
  find ov -maxdepth 1 -name 'w[0-9]*.mov' -exec mv -f {} ov/_velhas/ \;
  echo "$scene_digest" > ov/.cena
fi
windows=$(ask_python "print(len(project.read_json('plan.json')['windows']))")
if [ "$(count_windows)" -lt "$windows" ]; then
  need_time 40
  ready=$(bash render_windows.sh $(($(remaining) - 25)))
  [ "$ready" -ge "$windows" ] || stop "janelas prontas: $ready de $windows" 2
fi

# 7. Avatar em loop e fundo: refeitos se o visual do config.json mudou
if [ "$(cat ov/.kit 2>/dev/null)" != "$(cat engine/estilo_kit.txt)" ]; then
  mkdir -p ov/_velhas
  for file in ov/avatar_loop.mov "fundo_$slug.png" "fundo_preenchimento_$slug.mp4"; do
    if [ -e "$file" ]; then mv -f "$file" ov/_velhas/; fi
  done
  cp engine/estilo_kit.txt ov/.kit
fi
show_avatar=$(ask_python "print(int(project.channel_config()['visual']['avatar']['mostrar']))")
if [ "$show_avatar" = 1 ] && [ "$(seconds_of ov/avatar_loop.mov)" -lt 10 ]; then
  need_time 60
  node engine/ravatar.mjs || stop "avatar"
fi
[ -s "fundo_$slug.png" ] || node engine/bgshot.mjs || stop "fundo"
background="fundo_preenchimento_$slug.mp4"
needed=$(ask_python "print(int(project.read_json('plan.json')['dur'] + promo.project_cut().duration + 60))")
if [ "$(seconds_of "$background")" -lt "$needed" ]; then
  need_time 40
  # 30 s codificados uma vez e repetidos sem recodificar: o fundo é parado
  ffmpeg -v error -y -loop 1 -framerate 30 -t 30 -i "fundo_$slug.png" -c:v libx264 -preset veryfast -crf 16 -pix_fmt yuv420p ov/fundo_30s.mp4 ||
    stop "imagem de fundo"
  ffmpeg -v error -y -stream_loop $((needed / 30 + 1)) -i ov/fundo_30s.mp4 -t "$needed" -c copy "$background" || stop "vídeo de fundo"
fi

# 8. Efeitos sonoros e receita
node engine/ev.mjs || stop "eventos da cena"
python3 sfx_mix.py || stop "efeitos sonoros"
python3 gate_credits.py --write || stop "créditos do B-roll: canal desconhecido (anotar em Assets/fontes.tsv)"
python3 make_spec.py || stop "receita do rascunho"
if [ "${STOP_AT_SPEC:-0}" = 1 ]; then echo "PRONTO até a receita"; exit 0; fi

# 9. Rascunho do CapCut: nunca passa por cima de um rascunho que o usuário pode ter editado
CAPCUT_DRAFTS_DIR=$(ask_python "print(project.capcut_drafts_dir())") || stop "pasta do CapCut"
export CAPCUT_DRAFTS_DIR CAPCUT_RESUME=1
if [ -e "$CAPCUT_DRAFTS_DIR/$name/draft_content.json" ] && [ ! -e .rascunho_liberado ]; then
  stop "já existe um rascunho \"$name\": reler as edições dele, guardar cópia e então: touch animacao/.rascunho_liberado"
fi
need_time 30
python3 "$skill/scripts/capcut/precopy_media.py" capcut_spec.json $(($(remaining) - 20)) > copia.log 2>&1
grep -q "faltam 0" copia.log || { tail -1 copia.log; stop "cópia da mídia" 2; }
need_time 30
touch .rascunho_liberado
python3 "$skill/scripts/capcut/build_draft.py" capcut_spec.json > rascunho.log 2>&1 || { tail -3 rascunho.log | cut -c1-300; stop "build_draft.py"; }
python3 postprocess_draft.py || stop "ajustes finais do rascunho"
python3 transitions.py || stop "transições"
python3 gate_draft.py || stop "o rascunho montado não bate com o plano"
rm -f .rascunho_liberado
python3 gate_reused_broll.py --register

# 10. Kdenlive (opcional)
export_kdenlive=${EXPORT_KDENLIVE:-$(ask_python "print(int(project.channel_config()['montagem']['kdenlive']['exportar']))")}
path_map=${KDENLIVE_PATH_MAP:-$(ask_python "print(project.channel_config()['montagem']['kdenlive']['trocar_caminho'] or '')")}
if [ "$export_kdenlive" = 1 ]; then
  python3 "$skill/scripts/kdenlive/export_kdenlive.py" "$CAPCUT_DRAFTS_DIR/$name" --allow-missing \
    ${path_map:+--replace "$path_map"} || stop "exportação para o Kdenlive"
fi
echo "PRONTO: rascunho \"$name\" no CapCut"
