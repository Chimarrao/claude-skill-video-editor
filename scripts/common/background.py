"""Fundo padrão dos vídeos: a grade verde com o Tux. O fundo antigo, com códigos verdes caindo, foi aposentado."""

import subprocess
from pathlib import Path

# Pasta das imagens da marca
BRAND = Path(__file__).resolve().parents[2] / "assets" / "brand"
# O fundo é uma imagem parada; o vídeo sai dela
IMAGE = BRAND / "background_tux.png"
# Vídeo de 20 minutos, para o fundo ser um segmento só no CapCut. Fica fora do git e é refeito quando falta
VIDEO = BRAND / "background_tux_20min.mp4"
# Duração do vídeo de fundo e do trecho repetido, em segundos, e quadros por segundo
VIDEO_SECONDS, SAMPLE_SECONDS, FPS = 1200, 30, 30
# Começo do nome dos arquivos do fundo antigo, guardados só para projetos antigos
RETIRED_PREFIX = "background_filler"


class RetiredBackground(Exception):
    """O projeto usa o fundo antigo."""


def default_background():
    """Vídeo do fundo padrão, criado na primeira vez.

    Returns:
        Path: O vídeo de 20 minutos.
    """
    if not VIDEO.exists():
        build_video(IMAGE, VIDEO, VIDEO_SECONDS)
    return VIDEO


def build_video(image, output, seconds):
    """Transforma a imagem em vídeo: codifica um trecho curto e o repete, o que leva poucos segundos.

    Args:
        image (Path): Imagem do fundo.
        output (Path): Vídeo a criar.
        seconds (int): Duração.
    """
    sample, partial = output.with_name(f"{output.stem}_sample.mp4"), output.with_name(f"{output.stem}_partial.mp4")
    encoding = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-t", str(SAMPLE_SECONDS), "-i", str(image), *encoding, str(sample)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-stream_loop", str(seconds // SAMPLE_SECONDS), "-i", str(sample), "-t", str(seconds), "-c", "copy", str(partial)], check=True)
    partial.replace(output)
    sample.unlink()


def check_background(path):
    """Gate: recusa o fundo antigo.

    Args:
        path (Path): Vídeo de fundo do projeto.

    Returns:
        Path: O mesmo caminho.

    Raises:
        RetiredBackground: Se for o fundo antigo.
    """
    if Path(path).name.startswith(RETIRED_PREFIX):
        raise RetiredBackground(f"{Path(path).name} é o fundo antigo; tire o campo filler do spec para usar o padrão (grade verde com o Tux)")
    return Path(path)
