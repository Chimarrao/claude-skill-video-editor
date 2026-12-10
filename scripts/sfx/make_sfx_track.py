#!/usr/bin/env python3
"""Gera a TRILHA DE EFEITOS SONOROS (um .wav só, mudo entre os efeitos) a partir dos `events` do plan.json.
Vai para uma trilha SEPARADA ("SFX") no CapCut (regra do usuário 2026-12-09): ele ajusta o volume à mão e a skill lê os tempos do rascunho depois.
Uso (na pasta animacao/):  python <skill>/scripts/sfx/make_sfx_track.py [--out output/sfx_track.wav] [--gain 0.5]
Mapeamento (evento do plano -> som):  NOME-in (peça de animação entra) whoosh · NOME-gN / NOME-iN (passo do gráfico/item) tick · b_*-in (corte p/ B-roll) whoosh suave ·
NOME-out (sai) whoosh baixinho · end hit grave.  Sons-base em assets/sfx/ (regeneráveis: scripts/sfx/synth_sfx.sh).  Volumes BAIXOS por padrão (o usuário achou altos).
"""
import argparse, json, os, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SFX = HERE.parent.parent / "assets" / "sfx"
ap = argparse.ArgumentParser()
ap.add_argument("--plan", default="plan.json")
ap.add_argument("--out", default="output/sfx_track.wav")
ap.add_argument("--gain", type=float, default=0.5, help="ganho geral do stem (0-1)")
a = ap.parse_args()
plan = json.load(open(a.plan))
dur = plan["duration"] + 1

# (som, volume relativo) por tipo de evento
def pick(name):
    base, _, suf = name.rpartition("-")
    broll = base.startswith("b_")
    if name == "end": return ("hit", 0.35)
    if suf == "in": return ("whoosh", 0.12) if broll else ("whoosh", 0.22)
    if suf == "out": return ("whoosh", 0.06)
    if suf.startswith("i") and suf[1:].isdigit(): return ("tick", 0.20)
    if suf.startswith("g") or suf == "b1" or suf.startswith("b"): return ("pop", 0.16)
    return None

events = []
last = {}
for name, t in plan["events"]:
    p = pick(name)
    if not p: continue
    snd, vol = p
    if t - last.get(snd, -9) < 0.12: continue  # nunca dois iguais colados
    last[snd] = t
    events.append((t, snd, vol, name))
os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-t", f"{dur:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]
fc, labs = [], ["[0:a]"]
for i, (t, snd, vol, _) in enumerate(events):
    cmd += ["-i", str(SFX / f"{snd}.wav")]
    ms = int(t * 1000)
    fc.append(f"[{i+1}:a]aformat=sample_rates=44100:channel_layouts=stereo,adelay={ms}|{ms},volume={vol*a.gain/0.5:.3f}[s{i}]")
    labs.append(f"[s{i}]")
fc.append("".join(labs) + f"amix=inputs={len(labs)}:normalize=0:duration=first,alimiter=limit=0.9[a]")
cmd += ["-filter_complex", ";".join(fc), "-map", "[a]", a.out]
subprocess.run(cmd, check=True)
json.dump([dict(t=round(t, 3), sound=s, vol=v, event=n) for t, s, v, n in events], open(a.out.replace(".wav", "_events.json"), "w"), indent=1)
print(f"{len(events)} efeitos -> {a.out} (trilha separada; ganho {a.gain})")
