#!/usr/bin/env python3
"""Folha de contato de uma pasta de imagens, para olhar antes de usar: nome, tamanho e fundo claro ou escuro alternado.

Uso: sheet.py "padrão*[,outro*]" [saida.png] [--cols 6] [--cell 300] [--dir pasta]
"""

import argparse
import fnmatch
import sys
import tempfile
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.media import grid_sheet, on_background  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
# Fundos alternados: logo branca some no claro, logo preta some no escuro
BACKGROUNDS = ((255, 255, 255), (60, 60, 60))


def matching_files(folder, patterns):
    """Arquivos da pasta que batem com algum dos padrões separados por vírgula."""
    return sorted(path for path in Path(folder).iterdir() if not path.name.startswith(".") and any(fnmatch.fnmatch(path.name, pattern) for pattern in patterns.split(",")))


def image_cells(files, size):
    """Células da folha; arquivos que não abrem são pulados."""
    cells = []
    for path in files:
        try:
            image = Image.open(path).convert("RGBA")
        except OSError:
            continue
        cells.append((on_background(image, size, BACKGROUNDS[len(cells) % 2]), f"{path.name[:40]}  {image.width}x{image.height}"))
    return cells


def main(arguments=None):
    """Monta e grava a folha."""
    parser = argparse.ArgumentParser(description="Folha de contato de imagens")
    parser.add_argument("pattern")
    parser.add_argument("output", nargs="?", default=str(Path(tempfile.gettempdir()) / "folha_imagens.png"))
    parser.add_argument("--cols", type=int, default=6)
    parser.add_argument("--cell", type=int, default=300)
    parser.add_argument("--dir", default=str(ROOT / "images" / "private" / "originals"))
    options = parser.parse_args(arguments)
    cells = image_cells(matching_files(options.dir, options.pattern), options.cell)
    if not cells:
        sys.exit("nenhum arquivo")
    grid_sheet(cells, options.cols, options.cell, options.cell).save(options.output)
    print(options.output, len(cells), "imagens")


if __name__ == "__main__":
    main()
