#!/usr/bin/env python3
"""Folha de contato numerada para escrever descrições visuais. A folha mostra só números; o mapa número -> nome sai em JSON.

Uso: describe_sheet.py [--kind foto] [--start 0] [--n 48] [--all] [--out /tmp/desc_sheet]
Depois escreva {"número": "descrição"} e aplique: describe_apply.py lote.json --map /tmp/desc_sheet.json
"""

import argparse
import json
import sys
import tempfile
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.media import grid_sheet, on_background  # noqa: E402

# Raiz da skill
ROOT = Path(__file__).resolve().parents[2]
# Fundo das logos (claro) e das demais imagens
LOGO_BACKGROUND, PHOTO_BACKGROUND = (200, 200, 200), (90, 90, 90)


def pick_names(images, kind, include_reviewed, start, count):
    """Nomes, em ordem alfabética, das imagens que faltam descrever.

    Args:
        images (dict): Imagens do catálogo, por nome.
        kind (str): Tipo.
        include_reviewed (bool): Inclui as já descritas.
        start (int): Posição da primeira.
        count (int): Quantidade.

    Returns:
        list: Os nomes.
    """
    names = sorted(name for name, entry in images.items() if (not kind or entry["kind"] == kind) and (include_reviewed or entry.get("description_by") == "auto"))
    return names[start : start + count]


def thumbnail(entry, size):
    """Miniatura quadrada da imagem; None se o arquivo não abrir.

    Args:
        entry (dict): Registro da imagem no catálogo.
        size (int): Tamanho, em pixels.

    Returns:
        Optional[Image]: A miniatura, ou None.
    """
    background = LOGO_BACKGROUND if entry["kind"] == "logo" else PHOTO_BACKGROUND
    try:
        return on_background(Image.open(ROOT / "images" / "private" / "originals" / entry["file"]), size, background)
    except OSError:
        return None


def main(arguments=None):
    """Gera a folha, o mapa e lista a descrição atual de cada número.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    parser = argparse.ArgumentParser(description="Folha numerada para descrição visual")
    parser.add_argument("--kind", default="")
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--n", type=int, default=48)
    parser.add_argument("--cols", type=int, default=8)
    parser.add_argument("--cell", type=int, default=240)
    parser.add_argument("--all", action="store_true", help="inclui as já revisadas")
    parser.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "desc_sheet"))
    options = parser.parse_args(arguments)
    images = json.loads((ROOT / "database" / "image_catalog.json").read_text(encoding="utf8"))["images"]
    names = pick_names(images, options.kind, options.all, options.start, options.n)
    cells = [(thumbnail(images[name], options.cell), f"{number}") for number, name in enumerate(names, start=1)]
    grid_sheet(cells, options.cols, options.cell, options.cell).save(f"{options.out}.png")
    number_map = {str(number): name for number, name in enumerate(names, start=1)}
    Path(f"{options.out}.json").write_text(json.dumps(number_map, ensure_ascii=False), encoding="utf8")
    for number, name in number_map.items():
        print(number, name, "|", images[name].get("description", "")[:110])
    print(f"{len(names)} imagens → {options.out}.png")


if __name__ == "__main__":
    main()
