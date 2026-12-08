#!/usr/bin/env python3
"""Folha de contato de trechos de um vídeo-fonte para ESCOLHER/CONFERIR cortes de B-roll (1 quadro por passo, com o tempo da fonte).
Uso: range_sheet.py <video> <saida.png> <a:b> [<a:b> ...] [--step 1.0] [--cols 6]
Olhe a folha antes de fixar um trecho em broll_spec.py: título/logo do autor, legenda queimada, transição (quadro preto, "estilhaço"), rosto, tela parada."""
import argparse, os, subprocess, tempfile
from PIL import Image, ImageDraw

ap = argparse.ArgumentParser()
ap.add_argument("video"); ap.add_argument("out"); ap.add_argument("ranges", nargs="+")
ap.add_argument("--step", type=float, default=1.0); ap.add_argument("--cols", type=int, default=6)
a = ap.parse_args()
ts = []
for r in a.ranges:
    x, y = [float(v) for v in r.split(":")]
    t = x
    while t < y - 1e-6:
        ts.append(round(t, 2)); t += a.step
W, H = 320, 180
rows = (len(ts) + a.cols - 1) // a.cols
img = Image.new("RGB", (a.cols * W, rows * (H + 18)), (20, 20, 20)); d = ImageDraw.Draw(img)
for k, t in enumerate(ts):
    fp = tempfile.mktemp(suffix=".png")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(t), "-i", a.video, "-frames:v", "1", "-vf", f"scale={W}:{H}", fp])
    if os.path.exists(fp):
        img.paste(Image.open(fp), ((k % a.cols) * W, (k // a.cols) * (H + 18))); os.remove(fp)
    d.text(((k % a.cols) * W + 4, (k // a.cols) * (H + 18) + H + 3), f"{t:g}s", fill=(255, 255, 0))
img.save(a.out)
print(len(ts), "quadros ->", a.out)
