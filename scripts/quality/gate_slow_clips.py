#!/usr/bin/env python3
"""GATE clipes parados (regra do usuário 2026-12-09: "evite imagens estáticas ou vídeos muito parados por muito tempo; se o vídeo estiver lerdo, acelere para 2x — falta 2x no canal").
Mede o MOVIMENTO de cada trecho de B-roll do capcut_spec.json (diferença média entre quadros amostrados a 2 fps, 64x36 cinza) e lista os de velocidade 1,0x com pouco movimento
e mais de 6 s: sugere 2,0x (ou trocar de trecho). Aprendido ao ver 6 clipes que o usuário acelerou para 2,0x à mão no Mint 27.
Uso (em animacao/): python gate_slow_clips.py [capcut_spec.json] [--thr 1.6] [--min-dur 6]    · só avisa (exit 0); `--strict` sai com 1.
"""
import argparse, json, os, subprocess, sys
ap = argparse.ArgumentParser()
ap.add_argument("spec", nargs="?", default="capcut_spec.json")
ap.add_argument("--thr", type=float, default=1.6, help="movimento médio (0-255) abaixo do qual o trecho é 'parado'")
ap.add_argument("--min-dur", type=float, default=6.0)
ap.add_argument("--strict", action="store_true")
a = ap.parse_args()
spec = json.load(open(a.spec))

def motion(f, ss, dur):
    p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{ss:.2f}", "-t", f"{dur:.2f}", "-i", f, "-vf", "fps=2,scale=64:36,format=gray", "-f", "rawvideo", "-"], capture_output=True)
    d = p.stdout; n = 64 * 36; fr = [d[i:i + n] for i in range(0, len(d) - n + 1, n)]
    if len(fr) < 2: return 99.0
    tot = sum(sum(abs(x - y) for x, y in zip(fr[i], fr[i + 1])) / n for i in range(len(fr) - 1))
    return tot / (len(fr) - 1)

bad = 0
for c in spec["clips"]:
    sp = c.get("speed") or 1.0
    if not os.path.exists(c["file"]):
        print(f"AVISO arquivo não encontrado: {c['file']}"); continue
    src, dur = c["in"], (c["out"] - c["in"]) / sp
    if sp > 1.0 or dur < a.min_dur: continue
    m = motion(c["file"], src, min(dur * sp, 40))
    flag = m < a.thr
    print(f"{'AVISO' if flag else 'ok   '} {c.get('item') or c['file'].split('/')[-1][:30]:28s} {dur:5.1f}s mov={m:.2f}" + ("  → parado: acelere para 2,0x (ou troque o trecho)" if flag else ""))
    bad += flag
print(f"\n{bad} clipe(s) parado(s) a 1,0x" if bad else "\nsem clipes parados a 1,0x")
sys.exit(1 if (bad and a.strict) else 0)
