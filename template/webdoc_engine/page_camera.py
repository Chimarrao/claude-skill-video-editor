"""Aproximação suave do print de página: chega mais perto do marca-texto sem cortar texto nos lados."""

import numpy as np
from PIL import Image

# Tamanho da cena, em pixels
SCENE_WIDTH, SCENE_HEIGHT = 1280, 720
# Aproximação máxima
MAX_ZOOM = 1.14
# Aproximação menor que esta não vale a pena: a página fica parada
MIN_ZOOM = 1.03
# Folga entre o texto e a borda da tela, em pixels da cena
MARGIN = 16
# Diferença de tom, de 0 a 255, para um pixel contar como conteúdo
INK = 40
# Pixels de conteúdo que uma coluna precisa ter para não poder ser cortada
MIN_INK = 3


def content_sides(image):
    """Primeira e última coluna com conteúdo. O que vai de ponta a ponta (barra do topo, linha divisória) conta como fundo.

    Args:
        image (PIL.Image.Image): O print.

    Returns:
        tuple: Esquerda e direita, em pixels da cena.
    """
    gray = np.asarray(image.convert("L").resize((SCENE_WIDTH, SCENE_HEIGHT))).astype(int)
    columns = np.nonzero((np.abs(gray - gray[:, :1]) > INK).sum(axis=0) >= MIN_INK)[0]
    return (int(columns[0]), int(columns[-1]) + 1) if len(columns) else (0, SCENE_WIDTH)


def camera(image, rects):
    """Aproximação final da página, em volta de todos os marca-textos usados.

    Args:
        image (PIL.Image.Image): O print.
        rects (list): Caixas dos marca-textos (x, y, largura, altura), em pixels do print.

    Returns:
        dict: z (escala), x e y (deslocamento, em pixels da cena).
    """
    left, right = content_sides(image)
    free_left, free_right = max(0, left - MARGIN), max(0, SCENE_WIDTH - right - MARGIN)
    zoom = min(MAX_ZOOM, SCENE_WIDTH / (SCENE_WIDTH - free_left - free_right))
    scale = SCENE_WIDTH / image.width
    boxes = [[value * scale for value in rect] for rect in rects if 0 <= rect[1] < image.height]
    if not boxes or zoom < MIN_ZOOM:
        return {"z": 1, "x": 0, "y": 0}
    first_x, last_x = min(box[0] for box in boxes), max(box[0] + box[2] for box in boxes)
    first_y, last_y = min(box[1] for box in boxes), max(box[1] + box[3] for box in boxes)
    width, height = SCENE_WIDTH / zoom, SCENE_HEIGHT / zoom
    if last_y - first_y > height - 2 * MARGIN:
        return {"z": 1, "x": 0, "y": 0}
    # O corte de cada lado só pode comer a faixa vazia dele
    crop_left = min(max((first_x + last_x - width) / 2, SCENE_WIDTH - width - free_right, 0), free_left, SCENE_WIDTH - width)
    crop_top = min(max((first_y + last_y - height) / 2, 0), SCENE_HEIGHT - height)
    return {"z": round(zoom, 4), "x": round(-crop_left * zoom, 2), "y": round(-crop_top * zoom, 2)}
