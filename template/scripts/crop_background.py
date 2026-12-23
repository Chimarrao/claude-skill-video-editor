#!/usr/bin/env python3
"""Remove o fundo liso ligado às bordas; áreas da mesma cor dentro do desenho ficam.

Uso: crop_background.py entrada.png saida.png [tolerancia=14]
"""

import sys

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

# Lado dos cantos usados para descobrir a cor do fundo
CORNER = 6
# Distância de cor que ainda conta como fundo
DEFAULT_TOLERANCE = 14


def background_mask(pixels, tolerance):
    """Matriz com True no fundo: pixels da cor dos cantos que tocam alguma borda.

    Args:
        pixels (numpy.ndarray): Pixels da imagem.
        tolerance (float): Diferença de cor aceita.

    Returns:
        numpy.ndarray: A matriz.
    """
    corners = (pixels[:CORNER, :CORNER], pixels[:CORNER, -CORNER:], pixels[-CORNER:, :CORNER], pixels[-CORNER:, -CORNER:])
    color = np.median(np.concatenate([corner.reshape(-1, 3) for corner in corners]), axis=0)
    similar = np.sqrt(((pixels - color) ** 2).sum(2)) <= tolerance
    regions, _ = ndimage.label(similar)
    touching = set(regions[0, :]) | set(regions[-1, :]) | set(regions[:, 0]) | set(regions[:, -1])
    # A região 0 é o que NÃO parece fundo
    touching.discard(0)
    return np.isin(regions, list(touching))


def crop_background(image, tolerance=DEFAULT_TOLERANCE):
    """Devolve a imagem RGBA sem o fundo das bordas, recortada no conteúdo.

    Args:
        image (Image): A imagem.
        tolerance (float): Diferença de cor aceita.

    Returns:
        Image: A imagem.
    """
    image = image.convert("RGB")
    solid = ~background_mask(np.asarray(image).astype(float), tolerance)
    mask = Image.fromarray((solid * 255).astype("uint8")).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.8))
    output = image.convert("RGBA")
    output.putalpha(mask)
    return output.crop(output.getbbox())


def main(arguments):
    """Processa um arquivo.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    output = crop_background(Image.open(arguments[0]), float(arguments[2]) if len(arguments) > 2 else DEFAULT_TOLERANCE)
    output.save(arguments[1])
    print(output.size)


if __name__ == "__main__":
    main(sys.argv[1:])
