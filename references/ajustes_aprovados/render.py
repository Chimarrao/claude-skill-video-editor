"""Renderiza um ajuste em HTML para MP4, em 1080p e 60 quadros, sem som.

A página precisa ter a função seek(segundos). Ponha ao lado dela o fundo.png (o fundo_<slug>.png do vídeo).

Uso: render.py pagina.html saida.mp4 <segundos> [caminho do Chrome]
"""

import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

# Quadros por segundo do vídeo
FPS = 60


def render(page_file, output, seconds, chrome=None):
    """Grava a página, quadro a quadro.

    Args:
        page_file (str): Página HTML.
        output (str): Vídeo de saída.
        seconds (float): Duração.
        chrome (Optional[str]): Caminho do Chrome; None usa o do Playwright.
    """
    colors = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
    command = ["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(FPS), "-c:v", "mjpeg", "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"]
    command += ["-c:v", "libx264", "-crf", "12", "-preset", "fast", "-g", str(FPS), *colors, "-movflags", "+faststart", output]
    with sync_playwright() as playwright, subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        page = playwright.chromium.launch(executable_path=chrome, args=["--no-sandbox"]).new_page(viewport={"width": 1920, "height": 1080})
        page.goto(Path(page_file).resolve().as_uri())
        page.wait_for_timeout(500)
        for frame in range(round(FPS * seconds)):
            page.evaluate(f"seek({frame / FPS})")
            encoder.stdin.write(page.screenshot(type="jpeg", quality=97))


if __name__ == "__main__":
    render(sys.argv[1], sys.argv[2], float(sys.argv[3]), *sys.argv[4:5])
