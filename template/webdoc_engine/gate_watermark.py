#!/usr/bin/env python3
"""Gate de marca d'água: logo de outro canal parada no canto do B-roll, mesmo sem nenhum texto.

A leitura de texto (gate_burned_text.py) não vê símbolo. Aqui o que denuncia é o comportamento: um desenho pequeno que fica
no mesmo lugar o vídeo inteiro enquanto tudo em volta muda. Ícone de barra de tarefas também fica parado, mas a barra em volta
dele fica junto, e por isso não conta.

Uso: gate_watermark.py [--files VÍDEO...]      --files confere vídeos soltos, sem projeto
Saída: 0 = ok · 1 = há marca; a folha sheets/marcas.jpg mostra cada uma. Placar de jogo e relógio na tela também ficam parados:
depois de olhar, se for do próprio jogo ou sistema, WATERMARK_OK = {'LETRA'} no blocks.py.
"""

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

import project

# Quadros lidos por vídeo, espalhados do começo ao fim, e tamanho em que são comparados
SAMPLES, WIDTH, HEIGHT = 24, 640, 360
# Parte do vídeo ignorada no começo e no fim (abertura e tela final)
EDGE = 0.06
# Força mínima do contorno para contar como desenho (gradiente do Sobel)
MIN_EDGE = 60
# Parte dos quadros em que o contorno precisa ser o mesmo
MIN_PRESENCE = 0.85
# Largura e altura da marca, em parte da tela
MIN_SIDE, MAX_WIDTH, MAX_HEIGHT = 0.02, 0.28, 0.22
# Faixa junto às bordas onde uma marca costuma ficar, em parte da tela
MARGIN_X, MARGIN_Y = 0.3, 0.24
# Altura, em pixels, da barra do sistema no topo ou no pé: o que cabe nela é ícone, relógio ou painel
PANEL = 19
# Quanto o que está em volta precisa variar de um quadro para outro (desvio, em tons de cinza)
MIN_SURROUNDING = 16
# Parte do entorno que precisa variar
MIN_CHANGING_SHARE = 0.75
# Distância, em pixels, para juntar as letras ou partes de uma mesma marca
JOIN = 9
# Pixels de contorno mínimos dentro da marca
MIN_PIXELS = 40


def sample_frames(path, count=SAMPLES):
    """Quadros em cinza, espalhados pelo vídeo. Usa só os quadros-chave, que abrem na hora.

    Args:
        path (Path): O vídeo.
        count (int): Quantidade de quadros.

    Returns:
        ndarray: Quadros, altura e largura.
    """
    duration = project.media_duration(path)
    frames = []
    for moment in np.linspace(duration * EDGE, duration * (1 - EDGE), count):
        command = ["ffmpeg", "-v", "error", "-noaccurate_seek", "-skip_frame", "nokey", "-ss", f"{moment:.2f}", "-i", str(path), "-frames:v", "1", "-vf", f"scale={WIDTH}:{HEIGHT},format=gray", "-f", "rawvideo", "-"]
        raw = subprocess.run(command, capture_output=True).stdout
        if len(raw) == WIDTH * HEIGHT:
            frames.append(np.frombuffer(raw, np.uint8).reshape(HEIGHT, WIDTH))
    if len(frames) < count // 2:
        raise project.ProjectError(f"não deu para ler {path}")
    return np.stack(frames)


def steady_edges(frames):
    """Contornos que estão no mesmo lugar, com a mesma direção, na maior parte dos quadros.

    Args:
        frames (ndarray): Quadros em cinza.

    Returns:
        ndarray: Máscara de 0 e 255.
    """
    across = np.stack([cv2.Sobel(frame, cv2.CV_16S, 1, 0) for frame in frames])
    down = np.stack([cv2.Sobel(frame, cv2.CV_16S, 0, 1) for frame in frames])
    middle_x, middle_y = np.median(across, axis=0), np.median(down, axis=0)
    strength = np.hypot(middle_x, middle_y)
    # Quadro que combina com o contorno típico: aponta para o mesmo lado, com pelo menos metade da força
    agreement = (across * middle_x + down * middle_y) / np.maximum(strength, 1)
    presence = (agreement > strength / 2).mean(axis=0)
    return ((strength > MIN_EDGE) & (presence >= MIN_PRESENCE)).astype(np.uint8) * 255


def is_floating(box, frames_deviation, steady):
    """True se o entorno da caixa muda ao longo do vídeo, ou seja, se o desenho está por cima da imagem.

    Args:
        box (tuple): Esquerda, topo, largura e altura.
        frames_deviation (ndarray): Desvio de cada pixel ao longo do tempo.
        steady (ndarray): Máscara dos contornos parados.

    Returns:
        bool: True se flutua.
    """
    x, y, width, height = box
    reach = 14
    top, bottom, left, right = max(0, y - reach), min(HEIGHT, y + height + reach), max(0, x - reach), min(WIDTH, x + width + reach)
    ring = np.ones((bottom - top, right - left), bool)
    ring[max(0, y - 3 - top) : y + height + 3 - top, max(0, x - 3 - left) : x + width + 3 - left] = False
    around = frames_deviation[top:bottom, left:right][ring]
    still_drawing = steady[top:bottom, left:right][ring].any()
    return bool((around > MIN_SURROUNDING).mean() >= MIN_CHANGING_SHARE) and not still_drawing


def find_marks(frames):
    """Marcas paradas por cima de uma imagem que muda.

    Args:
        frames (ndarray): Quadros em cinza.

    Returns:
        list: Caixas (esquerda, topo, largura, altura), em pixels de WIDTH por HEIGHT.
    """
    steady = steady_edges(frames)
    deviation = frames.std(axis=0)
    joined = cv2.dilate(steady, np.ones((JOIN, JOIN), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(joined)
    marks = []
    for index in range(1, count):
        rows, columns = np.nonzero((labels == index) & (steady > 0))
        if len(rows) < MIN_PIXELS:
            continue
        box = int(columns.min()), int(rows.min()), int(np.ptp(columns)) + 1, int(np.ptp(rows)) + 1
        width, height = box[2] / WIDTH, box[3] / HEIGHT
        middle_x, middle_y = (box[0] + box[2] / 2) / WIDTH, (box[1] + box[3] / 2) / HEIGHT
        near_border = min(middle_x, 1 - middle_x) < MARGIN_X and min(middle_y, 1 - middle_y) < MARGIN_Y
        right_size = max(width, height) >= MIN_SIDE and width <= MAX_WIDTH and height <= MAX_HEIGHT
        in_panel = box[1] + box[3] <= PANEL or box[1] >= HEIGHT - PANEL
        if near_border and right_size and not in_panel and is_floating(box, deviation, steady):
            marks.append(box)
    return marks


def write_sheet(found, target):
    """Folha com um quadro de cada vídeo reprovado e a marca contornada.

    Args:
        found (list): Trios (nome, quadros, caixas).
        target (Path): Onde gravar.
    """
    tiles = []
    for name, frames, boxes in found:
        # Dois quadros distantes, lado a lado: a marca é o que não mudou
        for frame in (frames[len(frames) // 4], frames[3 * len(frames) // 4]):
            picture = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
            for x, y, width, height in boxes:
                cv2.rectangle(picture, (x - 4, y - 4), (x + width + 4, y + height + 4), (0, 176, 255), 2)
            cv2.putText(picture, name, (8, HEIGHT // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            tiles.append(picture)
    rows = [np.hstack(tiles[index : index + 2]) for index in range(0, len(tiles), 2)]
    target.parent.mkdir(exist_ok=True)
    cv2.imwrite(str(target), np.vstack(rows))


def inspect(path):
    """Quadros e marcas de um vídeo.

    Args:
        path (Path): O vídeo.

    Returns:
        tuple: Quadros e caixas.
    """
    frames = sample_frames(path)
    return frames, find_marks(frames)


def main():
    """Confere as fontes usadas no plano, ou os arquivos dados.

    Returns:
        int: 1 se alguma tiver marca.
    """
    if "--files" in sys.argv:
        targets, allowed = {Path(name).stem[:24]: Path(name) for name in sys.argv[sys.argv.index("--files") + 1 :]}, set()
    else:
        import blocks

        used = {clip["src"] for clip in project.read_json(project.ANIMATION_DIR / "plan.json")["clips"]}
        targets, allowed = {letter: project.find_source(blocks.SRC[letter]) for letter in sorted(used)}, set(getattr(blocks, "WATERMARK_OK", ()))
    targets = {name: path for name, path in targets.items() if name not in allowed}
    cv2.setNumThreads(1)
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(inspect, targets.values()))
    found = [(name, frames, boxes) for name, (frames, boxes) in zip(targets, results) if boxes]
    for name, _, boxes in found:
        where = ", ".join(f"{'topo' if y < HEIGHT / 2 else 'pé'} {'esquerdo' if x + width / 2 < WIDTH / 2 else 'direito'}" for x, y, width, _ in boxes)
        print(f"  !! fonte {name} ({targets[name].name[:60]}): desenho parado no canto ({where})")
    if found:
        sheet = project.ANIMATION_DIR / "sheets" / "marcas.jpg"
        write_sheet(found, sheet)
        print(f"GATE MARCA D'ÁGUA: {len(found)} fonte(s); olhar {sheet}")
        return 1
    print("GATE MARCA D'ÁGUA: ok")
    return 0


if __name__ == "__main__":
    project.run_cli(main)
