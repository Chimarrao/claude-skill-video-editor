#!/usr/bin/env python3
"""Remove o fundo de uma imagem e recorta no conteúdo.

Uso: remove_background.py entrada.png saida.png [flat|color]
  flat   objeto fotografado sobre fundo liso: apaga pela distância à cor dos cantos (padrão)
  color  logo colorida sobre fundo claro: mantém os pixels saturados e amplia 3x
"""

import sys

import numpy as np
from PIL import Image, ImageFilter

# Lado, em pixels, dos cantos usados para descobrir a cor do fundo
CORNER = 15
# Ampliação do modo "color"
COLOR_SCALE = 3


def corner_color(pixels, size=CORNER):
    """Cor mediana dos quatro cantos.

    Args:
        pixels (numpy.ndarray): Pixels da imagem.
        size (int): Tamanho, em pixels.

    Returns:
        numpy.ndarray: A cor.
    """
    corners = (pixels[:size, :size], pixels[:size, -size:], pixels[-size:, :size], pixels[-size:, -size:])
    return np.median(np.concatenate([corner.reshape(-1, 3) for corner in corners]), axis=0)


def saturation_alpha(pixels):
    """Opacidade (0 a 1) pela saturação: cinza e branco somem.

    Args:
        pixels (numpy.ndarray): Pixels da imagem.

    Returns:
        numpy.ndarray: A opacidade.
    """
    high, low = pixels.max(2) / 255, pixels.min(2) / 255
    return np.clip(((high - low) / (high + 1e-6) - 0.28) / 0.2, 0, 1)


def distance_alpha(pixels):
    """Opacidade (0 a 1) pela distância à cor do fundo.

    Args:
        pixels (numpy.ndarray): Pixels da imagem.

    Returns:
        numpy.ndarray: A opacidade.
    """
    distance = np.sqrt(((pixels - corner_color(pixels)) ** 2).sum(2))
    return np.clip((distance - 38) / 25, 0, 1)


def remove_background(image, mode="flat"):
    """Devolve a imagem RGBA sem fundo, recortada no conteúdo.

    Args:
        image (Image): A imagem.
        mode (str): color, pela saturação, ou flat, pela distância à cor do fundo.

    Returns:
        Image: A imagem.
    """
    image = image.convert("RGB")
    pixels = np.asarray(image).astype(float)
    alpha = saturation_alpha(pixels) if mode == "color" else distance_alpha(pixels)
    mask = Image.fromarray((alpha * 255).astype("uint8"))
    # Mediana tira pontos soltos, mínimo encolhe a borda suja, desfoque suaviza o contorno
    mask = mask.filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.0))
    if mode == "color":
        image = image.resize((image.width * COLOR_SCALE, image.height * COLOR_SCALE), Image.LANCZOS)
        mask = mask.resize(image.size, Image.LANCZOS)
    output = image.convert("RGBA")
    output.putalpha(mask)
    return output.crop(output.getbbox())


def main(arguments):
    """Processa um arquivo.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    source, target = arguments[:2]
    output = remove_background(Image.open(source), arguments[2] if len(arguments) > 2 else "flat")
    output.save(target)
    print(output.size)


if __name__ == "__main__":
    main(sys.argv[1:])
