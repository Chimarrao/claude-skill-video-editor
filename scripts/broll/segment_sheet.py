#!/usr/bin/env python3
"""Folha de contato detalhada de um trecho de vídeo, com no máximo 36 quadros.

Uso: segment_sheet.py <video> <inicio> <fim> [--step 1.0] [--output sheet_span.png]
Serve para conferir o trecho que vai entrar no B-roll: nitidez, marca d'água, texto legível.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.media import grab_frame, grid_sheet  # noqa: E402

MAX_FRAMES = 36
COLUMNS, WIDTH, HEIGHT = 6, 480, 270


def sheet_times(start, end, step):
    """Instantes da folha; o passo cresce quando o trecho é longo, para não passar do máximo."""
    step = max(step, (end - start) / MAX_FRAMES)
    times = []
    while start + len(times) * step < end - 1e-6 and len(times) < MAX_FRAMES:
        times.append(round(start + len(times) * step, 2))
    return times


def main(arguments=None):
    """Monta e grava a folha."""
    parser = argparse.ArgumentParser(description="Folha de contato de um trecho")
    parser.add_argument("video")
    parser.add_argument("start", type=float)
    parser.add_argument("end", type=float)
    parser.add_argument("--step", type=float, default=1.0)
    parser.add_argument("--output", default="sheet_span.png")
    options = parser.parse_args(arguments)
    cells = [(grab_frame(options.video, time, WIDTH, HEIGHT), f"{time:.1f}s") for time in sheet_times(options.start, options.end, options.step)]
    grid_sheet(cells, COLUMNS, WIDTH, HEIGHT).save(options.output)
    print(options.output)


if __name__ == "__main__":
    main()
