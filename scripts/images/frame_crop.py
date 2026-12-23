#!/usr/bin/env python3
"""Extrai UM quadro de um vídeo (B-roll do usuário) e recorta uma região → imagem da biblioteca (para jogos/telas que não existem em fontes públicas).
Uso: python frame_crop.py <video> <segundos> <nome_sem_ext> [--crop x0,y0,x1,y1 (frações 0–1)] [--kind obj|tela|foto] [--slug assunto]
Ex.: frame_crop.py ../assets/rx580.mp4 150 obj_game_alan_wake_2 --crop 0.19,0.0,0.5,0.82 --kind obj --slug game_alan_wake_2   (quadro do lado Windows sem o HUD de FPS)
Grava images/private/originals/<nome>.jpg e o catálogo (nonfree: frame de vídeo de terceiros, só ilustração)."""

import argparse, hashlib, json, os, subprocess, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ap = argparse.ArgumentParser()
ap.add_argument("video")
ap.add_argument("t", type=float)
ap.add_argument("name")
ap.add_argument("--crop", default="0,0,1,1")
ap.add_argument("--kind", default="tela")
ap.add_argument("--slug", default="frame")
ap.add_argument("--width", type=int, default=1600)
a = ap.parse_args()
from PIL import Image

tmp = os.path.join(tempfile.mkdtemp(), "f.png")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(a.t), "-i", a.video, "-frames:v", "1", tmp], check=True)
im = Image.open(tmp).convert("RGB")
x0, y0, x1, y1 = [float(v) for v in a.crop.split(",")]
im = im.crop((int(x0 * im.width), int(y0 * im.height), int(x1 * im.width), int(y1 * im.height)))
if im.width > a.width:
    im = im.resize((a.width, int(im.height * a.width / im.width)), Image.LANCZOS)
out = os.path.join(ROOT, "images", "private", "originals", a.name + ".jpg")
im.save(out, quality=90)
cat = json.load(open(os.path.join(ROOT, "database", "image_catalog.json"), encoding="utf8"))
cat["images"][a.name] = dict(
    name=a.name, file=a.name + ".jpg", width=im.width, height=im.height, aspect=round(im.width / im.height, 3), bytes=os.path.getsize(out),
    sha1=hashlib.sha1(open(out, "rb").read()).hexdigest(), kind=a.kind, subject=a.slug, tags=["frame", a.slug], license="quadro de vídeo de terceiros (ilustração)",
    nonfree=True, quality="ok", source_key=os.path.basename(a.video), source_url="", aspect_class="tall" if im.width / im.height < 0.8 else "wide", artist="",
)
json.dump(cat, open(os.path.join(ROOT, "database", "image_catalog.json"), "w", encoding="utf8"), ensure_ascii=False, indent=1, sort_keys=True)
print("ok", out, im.size)
