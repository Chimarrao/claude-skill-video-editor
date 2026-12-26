#!/usr/bin/env bash
# Roda todos os gates de qualidade de um projeto e diz quais falharam. Rode em animacao/.
#
# Uso: run_gates.sh             gates de antes do render
#      run_gates.sh --frames    também confere os quadros reais (precisa de output/project.mov e capcut_spec.json)
# ALLOW_EMPTY=id1,id2  cenas vazias de propósito, que o gate do plano deve aceitar
# ALLOW_SLOW=a,b       clipes parados de propósito, que o gate de clipe lento deve aceitar
# Nada vai para o render nem para o CapCut com gate vermelho.
set -uo pipefail

skill="$(cd "$(dirname "$0")/../.." && pwd)"
tests="$skill/scripts/tests"
quality="$skill/scripts/quality"
python=venv/bin/python
if [ ! -x "$python" ]; then python=python3; fi
# O filtro de clipes precisa do ambiente com o CLIP
python_clip=venv_align/bin/python
if [ ! -x "$python_clip" ]; then python_clip="$python"; fi

failures=()
# Roda uma etapa e anota se falhou: nome, comando
step() {
  local name="$1"
  shift
  printf "\n=== %s\n" "$name"
  if "$@"; then
    echo "    ✅ $name"
  else
    echo "    ❌ $name"
    failures+=("$name")
  fi
}

# O editor reescreve scene1.meta quando o render termina: com ele aberto, os testes leem um arquivo incompleto
if pgrep -f "render.mjs" >/dev/null; then
  echo "render.mjs ainda aberto: espere ele terminar antes de rodar os gates" >&2
  exit 2
fi

step "plan.py (STRICT)" env STRICT=1 "$python" plan.py
step "tsc" npx tsc --noEmit
step "motor: geometria, ritmo e alinhamento" "$python" "$tests/test_engine_geometry.py"
step "gate 2: regras de quadro" "$python" "$tests/test_frame_rules.py"
step "gate 1: testes do próprio gate" "$python" "$tests/test_gate_plan.py"
step "regras da lista com B-roll" "$python" "$tests/test_list_broll_rules.py"
step "clipes sem pessoas" "$python" "$tests/test_clips_without_people.py"
step "clipes: filtro CLIP+OCR" env TOKENIZERS_PARALLELISM=false "$python_clip" "$skill/scripts/broll/classify_frames.py" --clips
step "folhas dos clipes (OLHAR!)" "$python" "$quality/clip_sheets.py"
# Só o vídeo com trechos escolhidos no broll_spec.py passa pelo fit_broll.py; a lista sem B-roll não tem o que conferir
if [ -e broll_fit.json ] || [ -e broll_spec.py ]; then
  step "gate dos clipes: texto, cortes, preto e repetição" "$python" "$quality/gate_clips.py"
else
  printf "\n=== gate dos clipes: pulado, o projeto não tem broll_spec.py\n"
fi
step "gate 1: plano" "$python" "$quality/gate_plan.py" --allow-empty "${ALLOW_EMPTY:-}"
if [ "${1:-}" = "--frames" ]; then
  step "montagem do CapCut: marca" "$python" "$tests/test_capcut_brand.py"
  step "montagem do CapCut: overlay recortado" "$python" "$tests/test_capcut_overlay.py"
  step "clipe lento a 1x" "$python" "$quality/gate_slow_clips.py" --strict --allow "${ALLOW_SLOW:-}"
  step "gate 2: quadros reais" "$python" "$quality/gate_frames.py"
fi

echo
if [ "${#failures[@]}" -gt 0 ]; then
  echo "GATES VERMELHOS: ${failures[*]}"
  exit 1
fi
echo "TODOS OS GATES VERDES"
