#!/usr/bin/env python3
"""Analisa as imagens de uma pasta: tamanho, proporção, transparência e uso sugerido, com folha de contato para conferir.

Uso, em animacao/: analyze_images.py [pasta=../Assets] [--output images_analysis.json] [--contact-sheet sheet_images.png]
Usos sugeridos (é um palpite pelos números; o conteúdo só se confere na folha):
  screen      largura de 700 px ou mais, opaca: entra como tela
  low_screen  de 400 a 699 px: entra como tela pequena, nunca esticada
  logo        com transparência
  discard     menor que 400 px, ou faixa muito comprida
"""

import argparse
import json
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.media import grid_sheet, on_background  # noqa: E402

# Extensões aceitas
EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif")
# Limites, em pixels, para descartar e para usar como tela cheia
MIN_SIDE, SCREEN_WIDTH = 400, 700
# Proporção acima da qual a imagem é uma faixa
MAX_RATIO = 4
# Células da folha e fundo que deixa ver a transparência
CELL, COLUMNS, CELL_COLOR = 300, 5, (70, 70, 70)


def has_transparency(image):
    """A imagem tem mesmo pixels transparentes? (Ter canal alfa não basta.)

    Args:
        image (Image): A imagem.

    Returns:
        bool: True se há transparência de verdade.
    """
    if image.mode not in ("RGBA", "LA") and "transparency" not in image.info:
        return False
    return image.convert("RGBA").getchannel("A").getextrema()[0] < 250


def suggest_use(width, height, transparent):
    """Uso sugerido pelas dimensões e pela transparência.

    Args:
        width (int): Largura, em pixels.
        height (int): Altura, em pixels.
        transparent (bool): A imagem tem transparência.

    Returns:
        str: O uso, como logo ou discard.
    """
    ratio = width / height
    if min(width, height) < MIN_SIDE or ratio > MAX_RATIO or ratio < 1 / MAX_RATIO:
        return "discard"
    if transparent:
        return "logo"
    return "screen" if width >= SCREEN_WIDTH else "low_screen"


def analyze(path):
    """Ficha de uma imagem; arquivo ilegível vira "discard" com o erro.

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        dict: A ficha.
    """
    try:
        image = Image.open(path)
        transparent = has_transparency(image)
        pixels = image.convert("L").resize((32, 32))
    except (OSError, ValueError) as error:
        return {"file": path.name, "error": str(error), "use": "discard"}
    width, height = image.size
    brightness = sum(value * count for value, count in enumerate(pixels.histogram())) / (32 * 32)
    return {
        "file": path.name, "width": width, "height": height, "proportion": round(width / height, 2), "transparent": transparent,
        "luminosity": round(brightness), "kb": path.stat().st_size // 1024, "use": suggest_use(width, height, transparent),
    }


def sheet_cell(folder, result):
    """Miniatura e legenda de uma ficha.

    Args:
        folder (Path): Pasta.
        result (dict): Ficha da imagem.

    Returns:
        tuple: Miniatura e legenda.
    """
    caption = f"{result['file'][:30]} {result.get('width', '?')}x{result.get('height', '?')} {result['use']}"
    if "error" in result:
        return None, caption
    return on_background(Image.open(folder / result["file"]), CELL, CELL_COLOR), caption


def main(arguments=None):
    """Analisa a pasta, grava as fichas e a folha.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    parser = argparse.ArgumentParser(description="Analisa as imagens de uma pasta")
    parser.add_argument("folder", nargs="?", default="../Assets", type=Path)
    parser.add_argument("--output", default="images_analysis.json", type=Path)
    parser.add_argument("--contact-sheet", default="sheet_images.png")
    options = parser.parse_args(arguments)
    files = sorted(path for path in options.folder.iterdir() if path.suffix.lower() in EXTENSIONS and not path.name.startswith("."))
    results = [analyze(path) for path in files]
    options.output.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf8")
    grid_sheet([sheet_cell(options.folder, result) for result in results], COLUMNS, CELL, CELL).save(options.contact_sheet)
    print(f"{len(results)} imagens -> {options.output}, {options.contact_sheet}")
    for result in results:
        alpha = "alfa " if result.get("transparent") else ""
        print(f"  {result['use']:10s} {result.get('width', '?')}x{result.get('height', '?')} {alpha}{result['file']}")


if __name__ == "__main__":
    main()
