"""Chamadas ao ffmpeg/ffprobe e folhas de contato, para nenhum script repetir isso."""

import subprocess
import tempfile
from pathlib import Path

# Cor de fundo das folhas e do texto das legendas
SHEET_BACKGROUND = (25, 25, 25)
# Cor das legendas da folha
SHEET_TEXT = (255, 255, 0)


def probe(path, entries, *extra):
    """Valor que o ffprobe devolve para `entries` (ex.: "format=duration"), como texto; vazio se falhar.

    Args:
        path (Path): Caminho do arquivo.
        entries (str): Dados pedidos ao ffprobe.
        *extra (tuple): Opções extras.

    Returns:
        str: O valor.
    """
    command = ["ffprobe", "-v", "error", *extra, "-show_entries", entries, "-of", "csv=p=0", str(path)]
    return subprocess.run(command, capture_output=True, text=True).stdout.strip()


def duration_of(path):
    """Duração do arquivo em segundos; 0 se não der para ler.

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        float: Segundos.
    """
    return float(probe(path, "format=duration") or 0)


def grab_frame(video, seconds, width, height):
    """Um quadro do vídeo como imagem RGB no tamanho pedido; None se o quadro não existir.

    Args:
        video (Path): Arquivo de vídeo.
        seconds (float): Tempo, em segundos.
        width (int): Largura, em pixels.
        height (int): Altura, em pixels.

    Returns:
        Optional[Image]: O quadro, ou None.
    """
    from PIL import Image

    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "frame.png"
        scale = f"scale={width}:{height}"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{seconds:.3f}", "-i", str(video), "-frames:v", "1", "-vf", scale, str(target)])
        return Image.open(target).convert("RGB") if target.exists() else None


def grid_sheet(cells, columns, width, height, caption_height=18):
    """Folha de contato. `cells` é uma lista de (imagem ou None, legenda); devolve a imagem pronta.

    Args:
        cells (list): Pares (imagem, legenda).
        columns (int): Quantidade de colunas.
        width (int): Largura, em pixels.
        height (int): Altura, em pixels.
        caption_height (int): Altura da legenda, em pixels.

    Returns:
        Image: A folha.
    """
    from PIL import Image, ImageDraw

    rows = max(1, (len(cells) + columns - 1) // columns)
    row_height = height + caption_height
    sheet = Image.new("RGB", (columns * width, rows * row_height), SHEET_BACKGROUND)
    draw = ImageDraw.Draw(sheet)
    for index, (image, caption) in enumerate(cells):
        left, top = (index % columns) * width, (index // columns) * row_height
        if image is not None:
            sheet.paste(image, (left, top))
        draw.text((left + 4, top + height + 3), caption, fill=SHEET_TEXT)
    return sheet


def on_background(image, size, color):
    """Imagem RGBA reduzida para caber em `size` x `size`, centralizada sobre uma cor lisa.

    Args:
        image (Image): A imagem.
        size (int): Tamanho, em pixels.
        color (tuple): Cor de fundo.

    Returns:
        Image: A imagem.
    """
    from PIL import Image

    thumbnail = image.convert("RGBA")
    thumbnail.thumbnail((size, size))
    canvas = Image.new("RGB", (size, size), color)
    canvas.paste(thumbnail, ((size - thumbnail.width) // 2, (size - thumbnail.height) // 2), thumbnail)
    return canvas
