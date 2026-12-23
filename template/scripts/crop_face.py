#!/usr/bin/env python3
"""Recorta fotos em quadrados de 600x600 centrados no rosto (sem rosto, centraliza um pouco acima do meio).

Uso: crop_face.py pasta_entrada pasta_saida [prefixo=foto_]
"""

import sys
from pathlib import Path

from PIL import Image

# Lado da imagem final
OUTPUT_SIDE = 600
# O recorte tem esta quantidade de larguras de rosto
FACE_MARGIN = 2.6
# Extensões de imagem
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png")


def face_square(width, height, face=None):
    """Quadrado (esquerda, topo, lado) do recorte, sempre dentro da imagem. `face` é (x, y, largura, altura) ou None.

    Args:
        width (int): Largura, em pixels.
        height (int): Altura, em pixels.
        face (Optional[tuple]): Rosto encontrado.

    Returns:
        tuple: Esquerda, topo e lado.
    """
    if face is None:
        center_x, center_y, side = width / 2, height * 0.38, min(width, height)
    else:
        left, top, face_width, face_height = face
        # Um pouco abaixo do centro do rosto, para caber o queixo
        center_x, center_y = left + face_width / 2, top + face_height * 0.58
        side = min(width, height, face_width * FACE_MARGIN)
    return min(max(0, center_x - side / 2), width - side), min(max(0, center_y - side / 2), height - side), side


def largest_face(path, detector, width):
    """Maior rosto encontrado na foto, ou None.

    Args:
        path (Path): Caminho do arquivo.
        detector (cv2.CascadeClassifier): Detector de rostos.
        width (int): Largura usada na detecção.

    Returns:
        Optional[tuple]: O rosto, ou None.
    """
    import cv2

    gray = cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2GRAY)
    smallest = max(40, width // 12)
    faces = detector.detectMultiScale(gray, 1.1, 5, minSize=(smallest, smallest))
    return max(faces, key=lambda face: face[2] * face[3]) if len(faces) else None


def main(arguments):
    """Recorta todas as fotos da pasta.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    import cv2

    source, target = Path(arguments[0]), Path(arguments[1])
    prefix = arguments[2] if len(arguments) > 2 else "foto_"
    target.mkdir(parents=True, exist_ok=True)
    detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    for path in sorted(source.iterdir()):
        if path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        image = Image.open(path).convert("RGB")
        face = largest_face(path, detector, image.width)
        left, top, side = face_square(image.width, image.height, face)
        output = image.crop((int(left), int(top), int(left + side), int(top + side))).resize((OUTPUT_SIDE, OUTPUT_SIDE), Image.LANCZOS)
        name = f"{prefix}{path.stem}.jpg"
        output.save(target / name, quality=92)
        print(path.name, "rosto" if face is not None else "centro", "->", name)


if __name__ == "__main__":
    main(sys.argv[1:])
