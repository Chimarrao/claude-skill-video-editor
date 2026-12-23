#!/usr/bin/env python3
"""Folha de contato para conferir logos: cada PNG sobre fundo branco e sobre fundo escuro, com nome e tamanho.

Uso: logo_sheet.py saida.png a.png b.png ...
Toda logo nova é conferida nos dois fundos antes de entrar na biblioteca.
"""

import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.media import grid_sheet, on_background  # noqa: E402

# Lado de cada amostra, em pixels, e logos por linha
SIZE = 220
# Colunas da folha
COLUMNS = 4
# Fundo claro e fundo das animações
BACKGROUNDS = ((255, 255, 255), (14, 24, 40))


def logo_cell(path):
    """Uma logo nos dois fundos, lado a lado, e a legenda com nome e tamanho.

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        tuple: Imagem e legenda.
    """
    logo = Image.open(path).convert("RGBA")
    pair = Image.new("RGB", (2 * SIZE, SIZE))
    for index, color in enumerate(BACKGROUNDS):
        pair.paste(on_background(logo, SIZE, color), (index * SIZE, 0))
    return pair, f"{Path(path).name[:48]} {logo.width}x{logo.height}"


def main(arguments):
    """Monta e grava a folha.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    output, *files = arguments
    grid_sheet([logo_cell(file) for file in files], COLUMNS, 2 * SIZE, SIZE).save(output)
    print(output, len(files), "logos")


if __name__ == "__main__":
    main(sys.argv[1:])
