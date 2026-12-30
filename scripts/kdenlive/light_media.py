#!/usr/bin/env python3
"""Versão leve da mídia de um projeto do Kdenlive, para tocar sem travar em computador fraco.

O que pesa é misturar transparência na tela inteira. Aqui cada animação é juntada com o fundo e vira um MP4 comum, e o
avatar é recortado no quadradinho que ele ocupa. A imagem final é a mesma; só não dá mais para pôr a animação em cima de um B-roll.

Uso:
    light_media.py <pasta da mídia> <pasta leve> --background <vídeo do fundo>

Depois: export_kdenlive.py ... --light <pasta leve>
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

# Folga em volta do avatar, em pixels
MARGIN = 8
# Arquivo com o lugar do avatar recortado na tela
PLACES_FILE = "recortes.json"
# Quadros parados no fim de cada vídeo: usado até o último quadro, o Kdenlive pode mostrar esse quadro em branco
TAIL = 4
# Peças em MP4 que o projeto usa até o último quadro e por isso também ganham a folga
WHOLE_PIECES = ("promo_*.mp4", "transicao_*.mp4")
# Parte da tela abaixo da qual vale recortar em vez de juntar com o fundo
SMALL_AREA = 0.1


def ffmpeg(*arguments):
    """Roda o ffmpeg em prioridade baixa e com poucos núcleos: a pessoa pode estar usando o computador.

    Args:
        *arguments (str): Argumentos.
    """
    subprocess.run(["nice", "-n", "19", "ffmpeg", "-v", "error", "-y", *map(str, arguments)], check=True)


def frame_count(path):
    """Quantos quadros um vídeo tem.

    Args:
        path (Path): O vídeo.

    Returns:
        int: Os quadros.
    """
    command = ["ffprobe", "-v", "error", "-select_streams", "v", "-count_packets", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(path)]
    return int(subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip().strip(","))


def used_box(path, width=1920, height=1080):
    """Retângulo que a parte visível do vídeo ocupa ao longo dele todo, em pixels pares.

    Args:
        path (Path): Vídeo com transparência.
        width (int): Largura do quadro.
        height (int): Altura do quadro.

    Returns:
        tuple: Coluna, linha, largura e altura.
    """
    import numpy as np

    command = ["ffmpeg", "-v", "error", "-i", str(path), "-vf", "fps=2,alphaextract", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    raw = subprocess.run(command, capture_output=True, check=True).stdout
    seen = np.frombuffer(raw, np.uint8).reshape(-1, height, width).max(0) > 0
    rows, columns = np.where(seen.any(1))[0], np.where(seen.any(0))[0]
    left, top = max(0, columns[0] - MARGIN) // 2 * 2, max(0, rows[0] - MARGIN) // 2 * 2
    return int(left), int(top), int(min(width, columns[-1] + MARGIN) - left) // 2 * 2, int(min(height, rows[-1] + MARGIN) - top) // 2 * 2


def encode(inputs, graph, frames, target, threads):
    """Grava um MP4 de alta qualidade, com a folga no fim.

    Args:
        inputs (list): Arquivos de entrada; o som vem do último.
        graph (str): Filtros até a saída `[v]`, sem a folga.
        frames (int): Quadros do vídeo de origem.
        target (Path): MP4 de saída.
        threads (int): Núcleos usados.
    """
    colors = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
    encoder = ["-c:v", "libx264", "-preset", "fast", "-crf", "12", "-g", "15", "-bf", "2", "-aq-mode", "3", "-threads", threads, *colors, "-c:a", "aac", "-b:a", "320k"]
    partial = target.with_name("parcial_" + target.name)
    sources = [argument for path in inputs for argument in ("-threads", threads, "-i", path)]
    full_graph = f"{graph},tpad=stop_mode=clone:stop={TAIL},format=yuv420p[v]"
    ffmpeg(*sources, "-filter_complex", full_graph, "-map", "[v]", "-map", f"{len(inputs) - 1}:a?", "-frames:v", frames + TAIL, *encoder, partial)
    os.replace(partial, target)


def merge_with_background(source, background, target, threads):
    """Junta a animação com o fundo. A conta é feita em YUV, sem trocar a matriz de cor: o tom fica igual ao do fundo ao lado.

    Args:
        source (Path): Animação com transparência.
        background (Path): Vídeo do fundo.
        target (Path): MP4 de saída.
        threads (int): Núcleos usados.
    """
    graph = "[0:v]format=yuv444p[a];[1:v]format=yuva444p[b];[a][b]overlay=shortest=1:format=yuv444"
    encode([background, source], graph, frame_count(source), target, threads)


def main(arguments=None):
    """Converte o que falta. Pode ser interrompido e repetido.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        int: Código de saída.
    """
    parser = argparse.ArgumentParser(description="Mídia leve para o Kdenlive")
    parser.add_argument("media", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--background", type=Path, required=True)
    parser.add_argument("--threads", type=int, default=1)
    options = parser.parse_args(arguments)
    options.output.mkdir(parents=True, exist_ok=True)
    places_file = options.output / PLACES_FILE
    places = json.loads(places_file.read_text(encoding="utf8")) if places_file.exists() else {}
    for source in sorted(options.media.glob("*.mov")):
        if (options.output / f"{source.stem}.mp4").exists() or source.name in places:
            continue
        box = used_box(source)
        if box[2] * box[3] < SMALL_AREA * 1920 * 1080:
            left, top, width, height = box
            ffmpeg("-i", source, "-vf", f"crop={width}:{height}:{left}:{top},tpad=stop_mode=clone:stop={TAIL}", "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-qscale:v", "8", "-an", options.output / source.name)
            places[source.name] = box
            places_file.write_text(json.dumps(places), encoding="utf8")
        else:
            merge_with_background(source, options.background, options.output / f"{source.stem}.mp4", options.threads)
        print(f"leve: {source.name}", flush=True)
    for source in sorted(path for pattern in WHOLE_PIECES for path in options.media.glob(pattern)):
        if not (options.output / source.name).exists():
            encode([source], "[0:v]null", frame_count(source), options.output / source.name, options.threads)
    return 0


if __name__ == "__main__":
    sys.exit(main())
