#!/usr/bin/env python3
"""TESTE DO GATE 1 (gate_plan.py): injeta clipes repetidos/sobrepostos numa cópia do projeto e confirma que o P8 pega.
Rode em animacao/ depois de `plan.py`. Também confirma que o projeto limpo não dispara P8.
"""

import json, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GATE = HERE.parent / "quality" / "gate_plan.py"
cwd = Path.cwd()
failures = []


def plan_copy():
    """Cópia temporária com o que o gate lê.

    Returns:
        Path: A cópia.
    """
    tmp = Path(tempfile.mkdtemp(prefix="gp_"))
    (tmp / "src/scenes").mkdir(parents=True)
    for f in ("scenes.json", "menu.json", "broll.json", "scene1.meta"):
        if (cwd / "src/scenes" / f).exists():
            shutil.copy(cwd / "src/scenes" / f, tmp / "src/scenes" / f)
    for f in ("plan.json", "plan_data.py", "geometry.py"):
        shutil.copy(cwd / f, tmp / f)
    return tmp


def run_editor(tmp):
    """Executa o gate na cópia e devolve a saída.

    Args:
        tmp (Path): A cópia.

    Returns:
        str: A saída.
    """
    r = subprocess.run([sys.executable, str(GATE)], cwd=tmp, capture_output=True, text=True)
    return r.stdout + r.stderr


def expect_result(project_name, ok, detail_text=""):
    """Mostra e anota o resultado de uma verificação.

    Args:
        project_name (str): Nome da verificação.
        ok (bool): Resultado da verificação.
        detail_text (str): Detalhe mostrado quando falha.
    """
    print(("ok    " if ok else "FALHA ") + project_name + (f"  {detail_text}" if detail_text and not ok else ""))
    if not ok:
        failures.append(project_name)


# G1 projeto limpo não dispara P8
tmp = plan_copy()
expect_result("G1 projeto limpo sem erro P8/P9/P10", all(k not in run_editor(tmp) for k in ("P8 clipes", "P9 título", "P10 quadro")))

# G2 trecho repetido do mesmo vídeo
broll = json.load(open(tmp / "src/scenes/broll.json"))
dup = dict(broll[1])
dup["t_start"], dup["t_end"] = broll[-1]["t_end"] + 1, broll[-1]["t_end"] + 5
json.dump(broll + [dup], open(tmp / "src/scenes/broll.json", "w"))
expect_result("G2 P8 pega trecho repetido do mesmo arquivo", "P8 clipes" in run_editor(tmp) and "repete o trecho" in run_editor(tmp))

# G3 clipes sobrepostos na linha do tempo
tmp2 = plan_copy()
b2 = json.load(open(tmp2 / "src/scenes/broll.json"))
b2[1]["t_start"] = b2[0]["t_end"] - 2
json.dump(b2, open(tmp2 / "src/scenes/broll.json", "w"))
expect_result("G3 P8 pega clipes sobrepostos no tempo", "antes de o clip" in run_editor(tmp2))

# G4 P9: item de grafo entrando com o título cobrindo o palco; G5 P10: rótulo cortado na borda
tmp3 = plan_copy()
sc = json.load(open(tmp3 / "src/scenes/scenes.json"))
meta = json.load(open(tmp3 / "src/scenes/scene1.meta"))
ev = {e["name"]: e for e in meta["timeEvents"]}
target_time = None
for c in sc:
    pcs = c.get("pieces", [])
    title_text = next((q for q in pcs if q["slot"] == "overlay" and q["kind"] == "title"), None)
    graph_scene = next((q for q in pcs if q["kind"] == "graph" and q["props"].get("events")), None)
    if title_text and graph_scene and f"{c['id']}-{title_text['beat']}" in ev:
        target_time = (c, title_text, graph_scene)
        break
if target_time is None:
    print("pula  G4 (projeto sem cena com título + grafo; vale para listas)")
if target_time:
    c, title_text, graph_scene = target_time
    ev[graph_scene["props"]["events"][-1]]["targetTime"] = ev[f"{c['id']}-{title_text['beat']}"]["targetTime"] + 0.8
    json.dump(meta, open(tmp3 / "src/scenes/scene1.meta", "w"))
    expect_result("G4 P9 pega item de grafo entrando sob o título", "P9 título×grafo" in run_editor(tmp3))
tmp4 = plan_copy()
sc4 = json.load(open(tmp4 / "src/scenes/scenes.json"))
alvo5 = next((c for c in sc4 if c["kind"] == "graph"), None)
if alvo5 is None:
    print("pula  G5 (projeto sem GraphScene; vale para listas/webdoc com grafo de cena inteira)")
else:
    alvo5["items"][0]["x"] = 930  # rótulo/ícone para fora da área segura
    json.dump(sc4, open(tmp4 / "src/scenes/scenes.json", "w"))
    expect_result("G5 P10 pega item fora da área segura do quadro", "P10 quadro" in run_editor(tmp4))
for d in (tmp3, tmp4):
    shutil.rmtree(d, ignore_errors=True)

# G6 P11: legenda do B-roll entrando logo depois de uma animação sair (pisca-pisca); G7 P12: aspas/crase no texto da tela
tmp5 = plan_copy()
pl = json.load(open(tmp5 / "plan.json"))
anim_end = next((s[1] for spans in pl.get("life", {}).values() for s in spans), None)
if anim_end is None:
    print("pula  G6 (projeto sem animação em plan.json/life)")
else:
    pl["overlay_light"] = pl.get("overlay_light", []) + [[round(anim_end + 0.7, 2), round(anim_end + 5.7, 2)]]
    json.dump(pl, open(tmp5 / "plan.json", "w"))
    expect_result("G6 P11 pega legenda que entra logo depois da animação", "P11 legendas" in run_editor(tmp5))
tmp6 = plan_copy()
sc6 = json.load(open(tmp6 / "src/scenes/scenes.json"))
alvo6 = next((c for c in sc6 if c.get("label") or c.get("title")), None)
if alvo6 is None:
    sc6[0]["label"] = "Abre no `X11`"
else:
    alvo6["label" if alvo6.get("label") else "title"] = "Abre no `X11`"
json.dump(sc6, open(tmp6 / "src/scenes/scenes.json", "w"))
expect_result("G7 P12 pega crase/aspas em texto da tela", "P12 sem aspas" in run_editor(tmp6))
for d in (tmp5, tmp6):
    shutil.rmtree(d, ignore_errors=True)

shutil.rmtree(tmp, ignore_errors=True)
shutil.rmtree(tmp2, ignore_errors=True)
print(f"\n{'FALHOU' if failures else 'OK'} — {len(failures)} falha(s)")
sys.exit(1 if failures else 0)
