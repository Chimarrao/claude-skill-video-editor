#!/usr/bin/env python3
"""Gera versões leves (640x360, sem áudio) só dos trechos de B-roll escolhidos, para a prévia no editor de animação.

Uso, em animacao/: generate_proxies.py     (lê src/scenes/broll.json; grava src/videos/clip_NN.mp4 e filler.mp4)
Não mexe nos vídeos originais nem na montagem do CapCut.
"""

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# Pasta das versões leves
VIDEOS = Path("src/videos")
# Imagem do fundo padrão, que vira um vídeo curto
BACKGROUND = Path(__file__).resolve().parents[2] / "assets" / "brand" / "background_tux.png"
# Duração da versão leve do fundo, em segundos
BACKGROUND_SECONDS = 20
# Preenche 640x360 cortando o excesso, a 30 quadros por segundo
VIDEO_FILTER = "scale=640:360:force_original_aspect_ratio=increase,crop=640:360,fps=30"
# Opções do ffmpeg: arquivo pequeno e rápido de gerar
ENCODING = ["-an", "-vf", VIDEO_FILTER, "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-pix_fmt", "yuv420p", "-g", "30"]
# Conversões ao mesmo tempo
WORKERS = 4


def signature_of(clip):
    """Identifica o trecho: se o plano mudar e o número apontar para outro trecho, a versão leve antiga não serve.

    Args:
        clip (dict): Clipe do plano.

    Returns:
        str: Arquivo, início e fim.
    """
    return f"{clip['file']}|{clip['in']}|{clip['out']}"


def build_proxy(number, clip):
    """Gera a versão leve de um clipe, ou reaproveita se o trecho for o mesmo.

    Args:
        number (int): Número do clipe.
        clip (dict): Clipe do plano.

    Returns:
        Path: O vídeo leve.
    """
    output = VIDEOS / f"clip_{number:02d}.mp4"
    signature_file = output.with_name(f"{output.name}.src")
    if output.exists() and signature_file.exists() and signature_file.read_text(encoding="utf8") == signature_of(clip):
        return output
    span = ["-ss", str(clip["in"]), "-t", str(round(clip["out"] - clip["in"], 3))]
    subprocess.run(["ffmpeg", "-y", "-v", "error", *span, "-i", clip["file"], *ENCODING, str(output)], check=True)
    signature_file.write_text(signature_of(clip), encoding="utf8")
    return output


def main():
    """Gera todas as versões leves e o preenchimento."""
    clips = json.loads(Path("src/scenes/broll.json").read_text(encoding="utf8"))
    VIDEOS.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(WORKERS) as executor:
        list(executor.map(build_proxy, range(1, len(clips) + 1), clips))
    filler = VIDEOS / "filler.mp4"
    if not filler.exists():
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", str(BACKGROUND_SECONDS), "-i", str(BACKGROUND), *ENCODING, str(filler)], check=True)
    megabytes = sum(path.stat().st_size for path in VIDEOS.iterdir()) / 1e6
    print(f"{len(clips)} proxies + preenchimento em {VIDEOS}/ ({megabytes:.0f} MB)")


if __name__ == "__main__":
    main()
