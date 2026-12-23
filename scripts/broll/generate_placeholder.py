#!/usr/bin/env python3
"""Gera um vídeo de aviso (fundo escuro e texto) para trechos sem B-roll aproveitável, que o usuário troca à mão no CapCut.

Uso: generate_placeholder.py "<assunto>" --output ph.mp4 [--duration 60] [--detail "o que colocar aqui"]
"""

import argparse
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# Tamanho e quadros por segundo do vídeo
WIDTH, HEIGHT, FPS = 1920, 1080, 30
# Cor do fundo e do destaque
BACKGROUND, ACCENT = (46, 20, 20), (249, 38, 114)
# Fontes do macOS e do Linux, na ordem de preferência
FONTS = (
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
)


def load_font(size):
    """Primeira fonte do sistema que existir, para o texto ficar legível.

    Args:
        size (int): Tamanho, em pixels.

    Returns:
        ImageFont: A fonte.
    """
    path = next((font for font in FONTS if Path(font).exists()), None)
    return ImageFont.truetype(path, size) if path else ImageFont.load_default(size)


def placeholder_image(subject, detail=""):
    """Desenha o aviso.

    Args:
        subject (str): Assunto.
        detail (str): Detalhe.

    Returns:
        Image: A imagem.
    """
    image = Image.new("RGB", (WIDTH, HEIGHT), BACKGROUND)
    draw = ImageDraw.Draw(image)
    draw.rectangle((60, 60, WIDTH - 60, HEIGHT - 60), outline=ACCENT, width=8)
    lines = [(380, "B-ROLL MANUAL", 120, ACCENT), (540, subject, 72, (255, 255, 255)), (650, detail, 44, (200, 200, 200))]
    lines.append((900, "substitua este trecho por um vídeo seu", 40, (150, 150, 150)))
    for top, text, size, color in lines:
        if text:
            draw.text((WIDTH // 2, top), text, font=load_font(size), fill=color, anchor="mm")
    return image


def main(arguments=None):
    """Grava o vídeo.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    parser = argparse.ArgumentParser(description="Vídeo de aviso para trecho sem B-roll")
    parser.add_argument("subject")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--duration", type=float, default=60)
    parser.add_argument("--detail", default="")
    options = parser.parse_args(arguments)
    options.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        picture = Path(folder) / "placeholder.png"
        placeholder_image(options.subject, options.detail).save(picture)
        command = ["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-t", str(options.duration), "-i", str(picture)]
        subprocess.run([*command, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(FPS), str(options.output)], check=True)
    print(options.output)


if __name__ == "__main__":
    main()
