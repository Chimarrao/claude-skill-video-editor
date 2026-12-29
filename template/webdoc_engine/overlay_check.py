"""Separa texto colocado por cima do vídeo (legenda, título, selo) de texto que faz parte da cena (etiqueta de equipamento, tela, placa).

A pista é o movimento. Quando a câmera se mexe, o que está na cena anda junto com o que está em volta; o que foi colocado na edição
fica parado na tela. Com a câmera parada, a pista é a duração: legenda e título entram e saem no meio do plano; etiqueta e tela, não.
"""

import cv2
import numpy as np

# Vereditos
SCENE, OVERLAY, STEADY, UNKNOWN = "cena", "por cima", "fixo", "dúvida"
# Trecho lido em volta do achado, em segundos, e quadros por segundo dele
BEFORE, AFTER, FPS = 1.0, 1.0, 4
# Deslocamento mínimo do entorno, em pixels de 1280x720, para dizer que a câmera andou
MIN_CAMERA = 2.0
# O texto está parado quando anda menos que isto, em pixels
STILL = 0.5
# Prova de que o texto não saiu do lugar: diferença média da imagem em volta de cada ponto (0 a 255) e parte dos pontos que precisa bater
STILL_ERROR, STILL_SHARE = 9, 0.6
# Diferença aceita entre o texto e o entorno: em pixels, e em parte do deslocamento do entorno
SAME_PIXELS, SAME_SHARE = 1.0, 0.45
# Largura do entorno comparado, em pixels
RING = 130
# Pontos mínimos seguidos de cada lado para confiar na medida
MIN_POINTS = 6
# Diferença média entre quadros vizinhos que indica corte de cena
CUT = 38
# Câmera parada: folga antes e depois do achado, em segundos, e quadros por segundo
STEADY_MARGIN, STEADY_FPS = 4.0, 2
# Diferença média, de 0 a 255, a partir da qual o texto mudou, e quadros mínimos do plano para confiar
STEADY_CHANGE, STEADY_FRAMES = 9, 5
# Diferença de altura, em pixels, entre dois textos parados que são a mesma linha
SAME_PLACE = 6
# O topo da linha varia com as letras lidas: diferença aceita, em pixels
LINE_HEIGHT = 14
# Diferença entre dois achados fixos na tela: mais que isso é a cena andando devagar
FIXED_PLACE = 2
# Achados que são desenho, e não texto
DRAWN = ("SELO", "RABISCO")
# Texto pequeno, que só reprova se ficar parado com a câmera andando (crédito no canto)
SMALL = "SOBREPOSTO"
# Parte do quadro coberta por três tons para ser tela gravada, e não filmagem
SCREEN_SHARE = 0.65


def track(first, second, mask):
    """Deslocamento mediano dos pontos de uma região entre dois quadros.

    Args:
        first (numpy.ndarray): Quadro inicial, em cinza.
        second (numpy.ndarray): Quadro final, em cinza.
        mask (numpy.ndarray): Região dos pontos (255 dentro).

    Returns:
        Optional[numpy.ndarray]: Deslocamento (x, y), ou None se houver poucos pontos confiáveis.
    """
    points = cv2.goodFeaturesToTrack(first, 120, 0.01, 5, mask=mask)
    if points is None:
        return None
    options = {"winSize": (21, 21), "maxLevel": 4}
    moved, found, _ = cv2.calcOpticalFlowPyrLK(first, second, points, None, **options)
    back, found_back, _ = cv2.calcOpticalFlowPyrLK(second, first, moved, None, **options)
    good = (found.ravel() == 1) & (found_back.ravel() == 1) & (np.linalg.norm((points - back).reshape(-1, 2), axis=1) < 1)
    if good.sum() < MIN_POINTS:
        return None
    return np.median((moved - points).reshape(-1, 2)[good], axis=0)


def stays(first, second, mask):
    """True se o desenho dentro da região está igual e no mesmo lugar nos dois quadros.

    Com a câmera rápida, `track` é puxado pelo entorno e diz que um crédito parado andou. Aqui a procura fica só em volta do ponto.

    Args:
        first (numpy.ndarray): Quadro inicial, em cinza.
        second (numpy.ndarray): Quadro final, em cinza.
        mask (numpy.ndarray): Região dos pontos (255 dentro).

    Returns:
        bool: True se ficou parado.
    """
    points = cv2.goodFeaturesToTrack(first, 120, 0.01, 5, mask=mask)
    if points is None or len(points) < MIN_POINTS:
        return False
    moved, found, error = cv2.calcOpticalFlowPyrLK(first, second, points, None, winSize=(11, 11), maxLevel=0)
    near = np.linalg.norm((moved - points).reshape(-1, 2), axis=1) <= STILL
    return bool(((found.ravel() == 1) & near & (error.ravel() < STILL_ERROR)).mean() >= STILL_SHARE)


def region_masks(shape, box):
    """Máscaras do texto e do entorno dele.

    Args:
        shape (tuple): Altura e largura do quadro.
        box (tuple): x, y, largura e altura do texto.

    Returns:
        tuple: Máscara de dentro e máscara de fora.
    """
    x, y, width, height = box
    inside, around = np.zeros(shape, np.uint8), np.zeros(shape, np.uint8)
    inside[max(0, y) : y + height, max(0, x) : x + width] = 255
    around[max(0, y - RING) : y + height + RING, max(0, x - RING) : x + width + RING] = 255
    around[max(0, y - 12) : y + height + 12, max(0, x - 12) : x + width + 12] = 0
    return inside, around


def compare_motion(inside, around):
    """Veredito a partir dos dois deslocamentos.

    Args:
        inside (Optional[numpy.ndarray]): Deslocamento do texto.
        around (Optional[numpy.ndarray]): Deslocamento do entorno.

    Returns:
        str: SCENE, OVERLAY ou UNKNOWN.
    """
    if inside is None or around is None:
        return UNKNOWN
    camera = float(np.linalg.norm(around))
    if camera < MIN_CAMERA:
        return UNKNOWN
    if float(np.linalg.norm(inside)) <= STILL:
        return OVERLAY
    return SCENE if float(np.linalg.norm(inside - around)) <= max(SAME_PIXELS, SAME_SHARE * camera) else UNKNOWN


def judge(frames, center, box):
    """Compara o quadro do achado com os vizinhos do mesmo plano, do mais distante para o mais perto.

    Args:
        frames (list): Quadros em cinza, em ordem.
        center (int): Posição do quadro em que o texto foi achado.
        box (tuple): x, y, largura e altura do texto.

    Returns:
        str: SCENE, OVERLAY ou UNKNOWN.
    """
    masks = region_masks(frames[center].shape, box)
    first = last = center
    while first > 0 and cv2.absdiff(frames[first], frames[first - 1]).mean() < CUT:
        first -= 1
    while last < len(frames) - 1 and cv2.absdiff(frames[last], frames[last + 1]).mean() < CUT:
        last += 1
    verdicts = []
    for other in sorted((index for index in range(first, last + 1) if index != center), key=lambda index: -abs(index - center)):
        inside, around = (track(frames[center], frames[other], mask) for mask in masks)
        if stays(frames[center], frames[other], masks[0]):
            inside = np.zeros(2)
        verdicts.append(compare_motion(inside, around))
    if verdicts.count(OVERLAY) > verdicts.count(SCENE):
        return OVERLAY
    return SCENE if verdicts.count(SCENE) >= 2 else UNKNOWN


def is_steady(frames, center, box):
    """True se o texto está igual do começo ao fim do plano, com a câmera parada: etiqueta, placa, tela.

    Legenda e título entram e saem no meio do plano, então falham aqui. Um título fixo o plano inteiro passa: esse, só a folha de revisão pega.

    Args:
        frames (list): Quadros em cinza, em ordem, com folga antes e depois do achado.
        center (int): Posição do quadro em que o texto foi achado.
        box (tuple): x, y, largura e altura do texto.

    Returns:
        bool: True se está em todos os quadros do plano, e se o plano durou o bastante para dizer.
    """
    x, y, width, height = box
    window = slice(max(0, y - 4), y + height + 4), slice(max(0, x - 4), x + width + 4)
    reference = cv2.GaussianBlur(frames[center], (5, 5), 0)[window].astype(int)
    seen = 0
    for step in (-1, 1):
        index = center
        while 0 <= index + step < len(frames) and cv2.absdiff(frames[index], frames[index + step]).mean() < CUT:
            index += step
            if np.abs(cv2.GaussianBlur(frames[index], (5, 5), 0)[window].astype(int) - reference).mean() > STEADY_CHANGE:
                return False
            seen += 1
    return seen >= STEADY_FRAMES


def in_same_place(item, others):
    """True se outro instante tem um achado no mesmo lugar da tela.

    Args:
        item (tuple): Achado (instante, texto, caixa, veredito).
        others (list): Achados comparados.

    Returns:
        bool: True se tem.
    """
    return any(other[0] != item[0] and max(abs(a - b) for a, b in zip(item[2][:2], other[2][:2])) <= FIXED_PLACE for other in others)


def is_screen(frame):
    """True se o quadro é uma tela gravada (página, terminal, painel), e não uma filmagem: poucas cores cobrem quase tudo.

    Args:
        frame (numpy.ndarray): Quadro em BGR.

    Returns:
        bool: True se é tela.
    """
    tones = (cv2.resize(frame, (320, 180), interpolation=cv2.INTER_NEAREST) // 16).astype(int)
    counts = np.sort(np.bincount((tones[..., 0] * 256 + tones[..., 1] * 16 + tones[..., 2]).ravel()))[::-1]
    return counts[:3].sum() / counts.sum() >= SCREEN_SHARE


def camera_moves(frames, center):
    """True se o quadro inteiro se desloca perto do achado.

    Args:
        frames (list): Quadros em cinza, em ordem.
        center (int): Posição do quadro do achado.

    Returns:
        bool: True se a câmera anda.
    """
    everything = np.full(frames[center].shape, 255, np.uint8)
    shifts = [track(frames[center], frames[index], everything) for index in (0, len(frames) - 1) if index != center]
    return any(shift is not None and np.linalg.norm(shift) >= MIN_CAMERA for shift in shifts)


def in_line(kind, item, other):
    """True se os dois achados podem ser a mesma peça da edição: desenho no mesmo lugar, ou texto na mesma linha da tela.

    Args:
        kind (str): Tipo do primeiro achado.
        item (tuple): Achado (instante, texto, caixa, veredito).
        other (tuple): O outro.

    Returns:
        bool: True se podem.
    """
    if kind in DRAWN:
        return in_same_place(item, [other])
    return not other[1].startswith(DRAWN + (SMALL,)) and abs(item[2][1] - other[2][1]) <= LINE_HEIGHT


def rejected(findings):
    """Achados que reprovam o clipe.

    Reprova o que ficou parado na tela, na mesma linha, em dois instantes com a câmera andando. Na dúvida, reprova também, a não ser que o
    mesmo tipo de achado tenha andado com a cena neste clipe, ou que o mesmo texto já estivesse ali, igual, antes.

    Args:
        findings (list): Tuplas (instante, texto do achado, caixa, veredito).

    Returns:
        list: As tuplas reprovadas.
    """
    kinds = [item[1].split()[0] for item in findings]
    of_scene = {kind for kind, item in zip(kinds, findings) if item[3] == SCENE}
    overlays = [item for item in findings if item[3] == OVERLAY]
    steady = [item for item in findings if item[3] == STEADY]
    bad = []
    for kind, item in zip(kinds, findings):
        if item[3] == OVERLAY:
            if any(other[0] != item[0] and abs(other[2][1] - item[2][1]) <= SAME_PLACE for other in overlays):
                bad.append(item)
        elif item[3] == UNKNOWN and kind != SMALL and kind not in of_scene:
            # O que é posto na edição fica na mesma linha por mais de um instante; leitura solta é objeto passando
            if any(other[0] != item[0] and in_line(kind, item, other) for other in findings) and not in_same_place(item, [other for other in steady if other[0] < item[0]]):
                bad.append(item)
    return bad
