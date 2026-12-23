#!/usr/bin/env python3
"""Gera folhas de contato NUMERADAS para a descrição visual: cada célula mostra só o número; o mapa número→nome sai em JSON.
Uso: python describe_sheet.py --kind foto --start 0 --n 48 [--only-auto] → /tmp/desc_sheet.png + /tmp/desc_sheet.json ({"1": "nome", ...}) e imprime nome+descrição automática de cada número.
Depois escreva {"nome": "descrição"} e aplique com describe_apply.py."""

import argparse, json, os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ap = argparse.ArgumentParser()
ap.add_argument("--kind", default="")
ap.add_argument("--start", type=int, default=0)
ap.add_argument("--n", type=int, default=48)
ap.add_argument("--cols", type=int, default=8)
ap.add_argument("--cell", type=int, default=240)
ap.add_argument("--all", action="store_true", help="inclui as já revisadas (visual/manual)")
ap.add_argument("--out", default="/tmp/desc_sheet")
a = ap.parse_args()
cat = json.load(open(os.path.join(ROOT, "database", "image_catalog.json"), encoding="utf8"))["images"]
names = sorted(n for n, e in cat.items() if (not a.kind or e["kind"] == a.kind) and (a.all or e.get("description_by") == "auto"))
names = names[a.start : a.start + a.n]
C, rows = a.cell, (len(names) + a.cols - 1) // a.cols
sheet = Image.new("RGB", (a.cols * C, rows * C), (60, 60, 60))
d = ImageDraw.Draw(sheet)
try:
    font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 26)
except Exception:
    font = ImageFont.load_default()
m = {}
for i, n in enumerate(names):
    m[str(i + 1)] = n
    x, y = (i % a.cols) * C, (i // a.cols) * C
    d.rectangle([x, y, x + C - 3, y + C - 3], fill=(200, 200, 200) if cat[n]["kind"] == "logo" else (90, 90, 90))
    try:
        f = os.path.join(ROOT, "images", "private", "originals", cat[n]["file"])
        im = Image.open(f)
        im.draft("RGB", (C * 2, C * 2))
        im = im.convert("RGBA")
        im.thumbnail((C - 10, C - 10))
        sheet.paste(im, (x + (C - im.width) // 2, y + (C - im.height) // 2), im)
    except Exception:
        d.text((x + 10, y + C // 2), "ERRO", fill=(255, 0, 0), font=font)
    d.rectangle([x, y, x + 46, y + 32], fill=(0, 0, 0))
    d.text((x + 5, y + 2), str(i + 1), fill=(255, 255, 0), font=font)
sheet.save(a.out + ".png")
json.dump(m, open(a.out + ".json", "w"), ensure_ascii=False)
for k, n in m.items():
    print(k, n, "|", cat[n].get("description", "")[:110])
print(f"{len(m)} imagens → {a.out}.png")
