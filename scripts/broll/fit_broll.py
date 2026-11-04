#!/usr/bin/env python3
"""Encaixa o B-roll nas janelas do plano. Em animacao/: lê `plan.json` (janelas `BrollWindow` com tempo real) + `broll_spec.py` e grava `broll_fit.json`
(lista de (janela, arquivo, in, out, vel, t_start)) que o `plan_data.py` carrega (`BROLL = ...`).
broll_spec.py define `FILES = {"R5": "../assets/x.mp4"}` e `CLIPS = {"b_janela": [("R5", in_s), ("FR", in_s, out_s)], ...}`:
  - clipes em SEQUÊNCIA a partir do início da janela; `out` omitido = preenche até o fim da janela (ou até o clipe seguinte);
  - o último clipe é estendido (ou aparado) para a janela ficar TOTALMENTE coberta (nada de buraco no fim); janela sem entrada em CLIPS é ignorada.
Uso: python fit_broll.py   (rode plan.py antes, para o plan.json ter as janelas; depois rode plan.py de novo com o broll_fit.json)"""

import json, math, os, subprocess, sys

sys.path.insert(0, os.getcwd())
import broll_spec as S  # noqa: E402

plan = json.load(open("plan.json"))["windows"]
GAP = 0.06  # folga no fim da janela (a saída da cena é 0,3 s antes da próxima)
# APRENDIZADO (edição do usuário no CapCut, webdoc de jogos): ele ESTICA cada clipe 0,3 s para trás (cobre a saída da animação anterior) e 0,3 s para a
# frente (até a entrada da próxima cena), ficando sem micro-vãos entre clipes e animações. EXTEND=0.3 faz isso (0 desliga).
EXTEND = float(os.environ.get("BROLL_EXTEND", "0.3"))


def duration(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f], capture_output=True, text=True)
    return float(r.stdout.strip())


out, problems = [], []
for win, clips in S.CLIPS.items():
    if win not in plan:
        problems.append(f"janela '{win}' não existe no plano")
        continue
    a, b, kind = plan[win]
    t = max(0.0, math.ceil(a * 100) / 100 - EXTEND)  # começa 0,3 s antes (cobre a saída da cena anterior)
    end = b + EXTEND  # termina na entrada da próxima cena
    for k, c in enumerate(clips):
        f = S.FILES[c[0]]
        i0 = c[1]
        last = k == len(clips) - 1
        want = (c[2] - c[1]) if len(c) > 2 else (end - t)
        dur = min(want, end - t)
        if last:
            dur = end - t  # a última cobre o resto da janela
        if dur < 0.2:
            break
        cap = duration(f)
        if i0 + dur > cap:
            problems.append(f"{win}: clipe passa do fim do arquivo ({i0 + dur:.1f} > {cap:.1f})")
            dur = cap - i0
        out.append([win, f, round(i0, 2), round(i0 + dur, 2), 1.0, round(t, 2)])
        t += dur
json.dump(out, open("broll_fit.json", "w"), ensure_ascii=False, indent=0)
print(f"{len(out)} clipes em {len(S.CLIPS)} janelas -> broll_fit.json")
for p in problems:
    print("AVISO", p)
