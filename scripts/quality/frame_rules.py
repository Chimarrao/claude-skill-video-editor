"""Regras puras do gate de quadros, sem leitura de arquivo, para serem testadas com quadros sintéticos."""

import numpy as np

# Desvio de luminância abaixo do qual o quadro é liso
FLAT_DEVIATION = 4
# Média abaixo da qual o quadro é escuro
DARK_MEAN = 10
# Luminância que conta como pixel claro, e a fração mínima deles numa interface escura legítima
BRIGHT_LEVEL = 40
# Fração de pixels claros abaixo da qual o quadro conta como vazio
MIN_BRIGHT_RATIO = 0.01


def is_empty_footage(luminance):
    """Quadro de B-roll vazio? `luminance` é uma matriz 0-255.

    Preto total ou liso demais reprova. Interface escura com texto (terminal, por exemplo) tem média baixa, mas mais de 1% de
    pixels claros: é conteúdo legítimo e passa.

    Args:
        luminance (numpy.ndarray): Brilho dos pixels, de 0 a 255.

    Returns:
        bool: True se o quadro está vazio.
    """
    pixels = np.asarray(luminance, dtype=np.float32)
    bright_ratio = float((pixels > BRIGHT_LEVEL).mean())
    return bool(pixels.std() < FLAT_DEVIATION or (pixels.mean() < DARK_MEAN and bright_ratio < MIN_BRIGHT_RATIO))


def is_item_card(time, window, kind, menu_duration=3.7):
    """O instante cai na cartela de abertura de um item (terminal com o nome grande)? Ali um elemento grande é proposital.

    Args:
        time (float): Instante, em segundos.
        window (tuple): Janela da cena: início, fim e tipo.
        kind (str): Tipo.
        menu_duration (float): Duração da cartela de abertura do item, em segundos.

    Returns:
        bool: True se o instante cai na cartela.
    """
    return kind == "item" and window[0] <= time < window[0] + menu_duration + 0.3
