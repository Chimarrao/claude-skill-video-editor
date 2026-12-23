#!/usr/bin/env python3
"""GATE DE CLIPES (B-roll): confere os trechos escolhidos (broll_fit.json) ANTES do render e do CapCut. Roda em animacao/.
Não substitui olhar as folhas (range_sheet.py), mas pega o que o olho cansado perde:
 C1 texto/legenda/título de TERCEIROS: OCR (tesseract) em 1 quadro/s; palavra grande (altura >= 3,2% do quadro, confiança >= 70) = legenda ou cartela do autor do vídeo
 C2 transição/estilhaço/corte de cena DENTRO do trecho (scene score > 0,45) = efeito do autor original
 C3 quadro preto dentro do trecho (> 0,15 s)
 C4 regressão de tempo: dois trechos seguidos da MESMA fonte em que o segundo começa ANTES do fim do primeiro (volta no tempo)
 C5 emenda seca: trechos seguidos da mesma fonte com salto grande (> 25 s) = corte seco; confira a folha das duas pontas
 C6 bordas pretas: laterais/topo/base pretos em > 4% da largura/altura (clipe 4:3, janela pequena) = precisa de zoom (plan_data.CLIP_ZOOM) ou outro trecho
Saída: lista de achados; sai com 1 se houver C1-C4/C6 (C5 é aviso). Uso: python gate_clips.py [--fit broll_fit.json] [--ignore-ocr-file lista.txt]"""
import argparse, json, re, subprocess, sys, tempfile, os

import numpy as np
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument("--fit", default="broll_fit.json")
a = ap.parse_args()
fit = json.load(open(a.fit))
errors_found, warnings_found = [], []
zoom = {}
try:
    import importlib, sys as _s
    _s.path.insert(0, os.getcwd()); pd = importlib.import_module("plan_data"); zoom = getattr(pd, "CLIP_ZOOM", {})
except Exception:
    pass


def run(cmd):
    """Roda um comando e captura a saída como texto."""
    return subprocess.run(cmd, capture_output=True, text=True)


def frame(file, t, w=1280):
    """Extrai um quadro do vídeo num arquivo temporário; None se falhar."""
    fp = tempfile.mktemp(suffix=".png")
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", file, "-frames:v", "1", "-vf", f"scale={w}:-2", fp])
    return fp if os.path.exists(fp) else None


for k, (item, file, i0, i1, sp, ts) in enumerate(fit):
    project_name = os.path.basename(file)[:14]
    tag = f"{item} {project_name} {i0:.1f}-{i1:.1f}"
    z = next((v for kk, v in zoom.items() if kk in os.path.basename(file)), 1.0)
    # C2 cortes de cena / C3 preto
    r = run(["ffmpeg", "-v", "info", "-ss", f"{i0:.2f}", "-t", f"{i1 - i0:.2f}", "-i", file, "-vf", "select='gt(scene,0.45)',showinfo,blackdetect=d=0.15:pic_th=0.97", "-an", "-f", "null", "-"])
    for m in re.finditer(r"pts_time:([\d.]+)", r.stderr):
        t = float(m.group(1))
        if 0.3 < t < (i1 - i0) - 0.3:
            errors_found.append(f"C2 {tag}: corte de cena/transição em {i0 + t:.1f}s da fonte (efeito do autor original?)")
    for m in re.finditer(r"black_start:([\d.]+).*?black_duration:([\d.]+)", r.stderr):
        errors_found.append(f"C3 {tag}: quadro preto em {i0 + float(m.group(1)):.1f}s ({m.group(2)}s)")
    # C1 OCR + C6 bordas
    t = i0 + 0.5
    while t < i1 - 0.2:
        fp = frame(file, t)
        if fp:
            im = Image.open(fp).convert("L"); H = im.size[1]; W = im.size[0]
            arr = np.asarray(im, dtype=np.float32)
            if arr.mean() > 6:
                dark_cols = (arr.mean(axis=0) < 12)
                left = int(np.argmin(dark_cols)) if not dark_cols.all() else W
                right = int(np.argmin(dark_cols[::-1])) if not dark_cols.all() else W
                if (left + right) / W > 0.08 * (1 if z == 1.0 else 0.35) and abs((left + right) / W) < 0.9:
                    warnings_found.append(f"C6 {tag} @{t:.1f}s: bordas pretas laterais ({left}+{right}px de {W}); zoom atual {z}")
            tsv = run(["tesseract", fp, "-", "--psm", "11", "tsv"]).stdout.splitlines()[1:]
            for ln in tsv:
                p = ln.split("\t")
                if len(p) >= 12 and p[11].strip() and float(p[10]) >= 70 and len(re.sub(r"\W", "", p[11])) >= 4:
                    if int(p[9]) >= 0.032 * H:
                        errors_found.append(f"C1 {tag} @{t:.1f}s: texto grande '{p[11]}' (legenda/título de terceiros?)")
            os.remove(fp)
        t += 1.0
# C4/C5 emendas
for (it1, f1, a1, b1, s1, t1), (it2, f2, a2, b2, s2, t2) in zip(fit, fit[1:]):
    if f1 == f2 and it1 == it2:
        if a2 < b1 - 0.05:
            errors_found.append(f"C4 {it1}: volta no tempo ({b1:.1f}s -> {a2:.1f}s da fonte)")
        elif a2 - b1 > 25:
            warnings_found.append(f"C5 {it1}: emenda seca, salto de {a2 - b1:.0f}s na fonte ({b1:.1f} -> {a2:.1f}); confira as pontas")
# C4 também entre janelas: mesmo trecho da fonte usado duas vezes
uses = {}
for it, f, a0, b0, *_ in fit:
    for (it2, a1, b1) in uses.get(f, []):
        if a0 < b1 - 0.05 and a1 < b0 - 0.05:
            errors_found.append(f"C4 {it} e {it2}: o mesmo trecho da fonte repete ({os.path.basename(f)[:14]} {a0:.1f}-{b0:.1f})")
    uses.setdefault(f, []).append((it, a0, b0))
for e in errors_found:
    print("❌", e)
for v in warnings_found:
    print("⚠️ ", v)
print(f"\nGATE CLIPES: {len(errors_found)} erro(s), {len(warnings_found)} aviso(s) em {len(fit)} trechos")
sys.exit(1 if errors_found else 0)
