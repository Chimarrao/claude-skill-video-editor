#!/usr/bin/env python3
"""Pré-copia, em etapas retomáveis (≤ orçamento por chamada), a mídia de um spec para <draft>/media quando o disco é lento (VM).
Uso: CAPCUT_DRAFTS_DIR=... python3 precopy_media.py spec.json [orçamento_s=140]   (depois: CAPCUT_RESUME=1 build_draft.py spec.json)"""
import json, os, shutil, sys, time
from pathlib import Path
spec = json.load(open(sys.argv[1])); budget = float(sys.argv[2]) if len(sys.argv) > 2 else 140
root = Path(os.environ["CAPCUT_DRAFTS_DIR"]); media = root / spec["name"] / "media"; media.mkdir(parents=True, exist_ok=True)
files = [spec["voice"], spec.get("filler")] + [c["file"] for c in spec.get("clips", [])] + [p["file"] for p in spec.get("overlay_parts", [])] + ([spec["sfx"]["file"]] if spec.get("sfx") else [])
t0 = time.time(); left = 0
for f in files:
    if not f: continue
    src = Path(f); dst = media / src.name
    if dst.exists() and dst.stat().st_size == src.stat().st_size: continue
    if time.time() - t0 > budget: left += 1; continue
    tmp = media / (src.name + ".part"); shutil.copyfile(src, tmp); os.replace(tmp, dst); print("ok", src.name)
print("faltam", left)
