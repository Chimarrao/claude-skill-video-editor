#!/usr/bin/env python3
"""Tira um quadro de um vídeo, recorta uma região e guarda no banco privado (para telas sem imagem em fonte pública).

Uso: frame_crop.py <video> <segundos> <nome sem extensão> [--crop x0,y0,x1,y1] [--kind obj|tela|foto] [--slug assunto] [--width 1600]
O recorte é em frações de 0 a 1. A imagem entra como não livre: quadro de vídeo de terceiros, só ilustração.
"""

import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

# Raiz da skill
ROOT = Path(__file__).resolve().parents[2]
# Catálogo das imagens colhidas
CATALOG = ROOT / "database" / "image_catalog.json"
# Imagens originais colhidas
ORIGINALS = ROOT / "images" / "private" / "originals"
# Abaixo desta proporção a imagem é "em pé"
TALL_RATIO = 0.8


def crop_fraction(image, fractions, max_width):
    """Recorta por frações do quadro e reduz se passar da largura máxima.

    Args:
        image (Image): A imagem.
        fractions (tuple): Esquerda, topo, direita e base, de 0 a 1.
        max_width (int): Largura máxima.

    Returns:
        Image: O recorte.
    """
    left, top, right, bottom = fractions
    cropped = image.crop((int(left * image.width), int(top * image.height), int(right * image.width), int(bottom * image.height)))
    if cropped.width > max_width:
        cropped = cropped.resize((max_width, int(cropped.height * max_width / cropped.width)), Image.LANCZOS)
    return cropped


def catalog_entry(name, path, size, kind, subject, video):
    """Registro da imagem no catálogo do banco.

    Args:
        name (str): Nome.
        path (Path): Caminho do arquivo.
        size (tuple): Largura e altura.
        kind (str): Tipo.
        subject (str): Assunto.
        video (Path): Arquivo de vídeo.

    Returns:
        dict: O registro.
    """
    width, height = size
    ratio = width / height
    return {
        "name": name, "file": path.name, "width": width, "height": height, "aspect": round(ratio, 3), "bytes": path.stat().st_size,
        "sha1": hashlib.sha1(path.read_bytes()).hexdigest(), "kind": kind, "subject": subject, "tags": ["frame", subject],
        "license": "quadro de vídeo de terceiros (ilustração)", "nonfree": True, "quality": "ok", "source_key": Path(video).name,
        "source_url": "", "aspect_class": "tall" if ratio < TALL_RATIO else "wide", "artist": "",
    }


def main(arguments=None):
    """Extrai, recorta, grava a imagem e registra no catálogo.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    parser = argparse.ArgumentParser(description="Quadro de vídeo -> imagem do banco")
    parser.add_argument("video")
    parser.add_argument("seconds", type=float)
    parser.add_argument("name")
    parser.add_argument("--crop", default="0,0,1,1")
    parser.add_argument("--kind", default="tela")
    parser.add_argument("--slug", default="frame")
    parser.add_argument("--width", type=int, default=1600)
    options = parser.parse_args(arguments)
    with tempfile.TemporaryDirectory() as folder:
        raw = Path(folder) / "frame.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(options.seconds), "-i", options.video, "-frames:v", "1", str(raw)], check=True)
        image = crop_fraction(Image.open(raw).convert("RGB"), [float(value) for value in options.crop.split(",")], options.width)
    output = ORIGINALS / f"{options.name}.jpg"
    image.save(output, quality=90)
    catalog = json.loads(CATALOG.read_text(encoding="utf8"))
    catalog["images"][options.name] = catalog_entry(options.name, output, image.size, options.kind, options.slug, options.video)
    CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf8")
    print("ok", output, image.size)


if __name__ == "__main__":
    main()
