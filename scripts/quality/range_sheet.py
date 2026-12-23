#!/usr/bin/env python3
"""Folha de contato de trechos de um vídeo-fonte, para escolher ou conferir cortes de B-roll (com o tempo da fonte).

Uso: range_sheet.py <video> <saida.png> <a:b> [<a:b> ...] [--step 1.0] [--cols 6]
Olhe a folha antes de fixar um trecho: logo do autor, legenda queimada, transição, rosto, tela parada.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.media import grab_frame, grid_sheet  # noqa: E402

# Tamanho de cada quadro na folha
WIDTH, HEIGHT = 320, 180


def sample_times(ranges, step):
    """Instantes a amostrar nos trechos "início:fim" dados.

    Args:
        ranges (list): Trechos no formato início:fim.
        step (float): Intervalo entre as amostras, em segundos.

    Returns:
        list: Os instantes.
    """
    times = []
    for text in ranges:
        start, end = (float(value) for value in text.split(":"))
        count = 0
        while start + count * step < end - 1e-6:
            times.append(round(start + count * step, 2))
            count += 1
    return times


def main(arguments=None):
    """Monta e grava a folha.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    parser = argparse.ArgumentParser(description="Folha de contato de trechos de um vídeo")
    parser.add_argument("video")
    parser.add_argument("output")
    parser.add_argument("ranges", nargs="+", metavar="inicio:fim")
    parser.add_argument("--step", type=float, default=1.0)
    parser.add_argument("--cols", type=int, default=6)
    options = parser.parse_args(arguments)
    times = sample_times(options.ranges, options.step)
    cells = [(grab_frame(options.video, time, WIDTH, HEIGHT), f"{time:g}s") for time in times]
    grid_sheet(cells, options.cols, WIDTH, HEIGHT).save(options.output)
    print(len(times), "quadros ->", options.output)


if __name__ == "__main__":
    main()
