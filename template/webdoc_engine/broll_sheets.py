#!/usr/bin/env python3
"""Folhas de contato para escolher B-roll.

Uso:
    broll_sheets.py            visão geral: 6 quadros de cada vídeo de Assets/videos (sheets/videos_N.jpg)
    broll_sheets.py U D        folha densa das fontes U e D: 64 quadros com o segundo de cada um (sheets/fonte_U.jpg)
"""

import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw

import project

# Pastas dos vídeos e das folhas
VIDEOS_DIR = project.VIDEO_DIR / "Assets" / "videos"
# Pasta das folhas de contato
SHEETS_DIR = project.ANIMATION_DIR / "sheets"
# Quadros por vídeo na visão geral, e vídeos por folha
OVERVIEW_FRAMES = 6
# Fontes em cada folha da visão geral
OVERVIEW_ROWS = 8
# Folha densa: total de quadros e colunas
DENSE_FRAMES = 64
# Colunas da folha densa
DENSE_COLUMNS = 8
# Altura da faixa de texto acima de cada miniatura
LABEL_HEIGHT = 14


def spread_times(duration, count):
    """`count` instantes igualmente espalhados, no meio de cada fatia do vídeo.

    Args:
        duration (float): Duração, em segundos.
        count (int): Quantidade.

    Returns:
        list: Os instantes.
    """
    return [duration * (index + 0.5) / count for index in range(count)]


def grab_thumbnail(path, seconds, size, folder):
    """Extrai um quadro reduzido; devolve um retângulo cinza se o vídeo não tiver esse instante.

    Args:
        path (Path): Caminho do arquivo.
        seconds (float): Tempo, em segundos.
        size (tuple): Largura e altura.
        folder (Path): Pasta.

    Returns:
        Image: O quadro.
    """
    output = Path(folder) / f"{abs(hash((str(path), seconds)))}.jpg"
    command = ["ffmpeg", "-v", "error", "-y", "-ss", f"{seconds:.2f}", "-i", str(path), "-frames:v", "1"]
    command += ["-vf", f"scale={size[0]}:{size[1]}:force_original_aspect_ratio=decrease,format=rgb24,pad={size[0]}:{size[1]}:(ow-iw)/2:(oh-ih)/2", str(output)]
    subprocess.run(command, check=False)
    if not output.exists():
        return Image.new("RGB", size, (90, 90, 90))
    with Image.open(output) as image:
        return image.convert("RGB")


def compose(cells, columns, size):
    """Monta a folha a partir de (rótulo, miniatura), da esquerda para a direita.

    Args:
        cells (list): Pares (imagem, legenda).
        columns (int): Quantidade de colunas.
        size (tuple): Largura e altura da miniatura.

    Returns:
        Image: A folha.
    """
    rows = -(-len(cells) // columns)
    sheet = Image.new("RGB", (size[0] * columns, (size[1] + LABEL_HEIGHT) * rows), "black")
    pen = ImageDraw.Draw(sheet)
    for index, (label, thumbnail) in enumerate(cells):
        x, y = index % columns * size[0], index // columns * (size[1] + LABEL_HEIGHT)
        pen.text((x + 3, y + 1), label, fill="yellow")
        sheet.paste(thumbnail, (x, y + LABEL_HEIGHT))
    return sheet


def source_cells(path, count, size, label):
    """Miniaturas de um vídeo com rótulo. `label` recebe (índice, segundo) e devolve o texto.

    Args:
        path (Path): Caminho do arquivo.
        count (int): Quantidade.
        size (tuple): Largura e altura da miniatura.
        label (Callable): Cria o rótulo de cada miniatura.

    Returns:
        list: Pares (rótulo, miniatura).
    """
    times = spread_times(project.media_duration(path), count)
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(4) as pool:
        thumbnails = list(pool.map(lambda moment: grab_thumbnail(path, moment, size, folder), times))
    return [(label(index, moment), thumbnail) for index, (moment, thumbnail) in enumerate(zip(times, thumbnails))]


def dense_sheet(letter):
    """Folha densa de uma fonte do blocks.py.

    Args:
        letter (str): Letra da fonte de vídeo.

    Returns:
        Path: A folha.
    """
    from blocks import SRC

    path = project.find_source(SRC[letter], VIDEOS_DIR)
    cells = source_cells(path, DENSE_FRAMES, (240, 135), lambda _, moment: f"{letter} {moment:.0f}s")
    output = SHEETS_DIR / f"fonte_{letter}.jpg"
    compose(cells, DENSE_COLUMNS, (240, 135)).save(output, quality=80)
    return output


def overview_sheets():
    """Visão geral de todos os vídeos baixados.

    Returns:
        list: As folhas.
    """
    videos = [path for path in sorted(VIDEOS_DIR.glob("*")) if path.suffix.lower() in project.VIDEO_EXTENSIONS]
    outputs = []
    for page in range(0, len(videos), OVERVIEW_ROWS):
        cells = []
        for path in videos[page : page + OVERVIEW_ROWS]:
            cells += source_cells(path, OVERVIEW_FRAMES, (213, 120), lambda index, moment, name=path.name: name[:34] if index == 0 else f"{moment:.0f}s")
        output = SHEETS_DIR / f"videos_{page // OVERVIEW_ROWS + 1}.jpg"
        compose(cells, OVERVIEW_FRAMES, (213, 120)).save(output, quality=78)
        outputs.append(output)
    return outputs


def main():
    """Gera as folhas pedidas e mostra os caminhos.

    Returns:
        int: 0.
    """
    SHEETS_DIR.mkdir(exist_ok=True)
    outputs = [dense_sheet(letter) for letter in sys.argv[1:]] if len(sys.argv) > 1 else overview_sheets()
    print("\n".join(str(output) for output in outputs) or "nenhum vídeo em Assets/videos")
    return 0


if __name__ == "__main__":
    project.run_cli(main)
