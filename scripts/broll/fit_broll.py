#!/usr/bin/env python3
"""Encaixa o B-roll nas janelas do plano, sem deixar buracos.

Uso, em animacao/: fit_broll.py     (rode plan.py antes e depois)
Lê plan.json e broll_spec.py, e grava broll_fit.json: [janela, arquivo, entrada, saída, velocidade, início no vídeo].
broll_spec.py define FILES = {"R5": "../assets/x.mp4"} e CLIPS = {"b_janela": [("R5", entrada), ("FR", entrada, saída)]}:
os clipes entram em sequência; sem saída, o clipe vai até o fim da janela; o último sempre cobre o que sobrar.
BROLL_EXTEND=0.3 é quanto cada janela avança sobre as transições vizinhas, em segundos (0 desliga).
"""

import json
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.media import duration_of  # noqa: E402

# Folga padrão em volta da janela, em segundos
DEFAULT_EXTEND = 0.3
# Pedaço menor que isto não vira clipe
MIN_CLIP = 0.2


def window_span(name, windows, extend):
    """Início e fim da janela já estendidos. Entre duas janelas de B-roll vizinhas, o vão é dividido ao meio.

    Args:
        name (str): Nome da janela.
        windows (dict): Janelas de B-roll.
        extend (float): Folga, em segundos.

    Returns:
        tuple: Início e fim.
    """
    start, end, _ = windows[name]
    others = [(first, last) for other, (first, last, kind) in windows.items() if other != name and kind == "broll"]
    limit = 2 * extend + 0.05
    left = min([extend] + [(start - last) / 2 for _, last in others if 0 < start - last <= limit])
    right = min([extend] + [(first - end) / 2 for first, _ in others if 0 < first - end <= limit])
    return max(0.0, math.ceil(start * 100) / 100 - left), end + right


def fit_window(name, clips, files, span, length_of):
    """Clipes de uma janela. `length_of` devolve a duração de um arquivo. Devolve (clipes, avisos).

    Args:
        name (str): Nome.
        clips (list): Clipes do plano.
        files (dict): Arquivos por nome.
        span (tuple): Início e fim da janela.
        length_of (Callable): Devolve a duração de um arquivo.

    Returns:
        tuple: Clipes e avisos.
    """
    cursor, end = span
    fitted, warnings = [], []
    for index, (key, source_in, *source_out) in enumerate(clips):
        length = end - cursor
        if source_out and index < len(clips) - 1:
            length = min(source_out[0] - source_in, length)
        if length < MIN_CLIP:
            break
        available = length_of(files[key])
        if source_in + length > available:
            warnings.append(f"{name}: clipe passa do fim do arquivo ({source_in + length:.1f} > {available:.1f})")
            length = available - source_in
        fitted.append([name, files[key], round(source_in, 2), round(source_in + length, 2), 1.0, round(cursor, 2)])
        cursor += length
    return fitted, warnings


def main():
    """Encaixa todas as janelas de broll_spec.py."""
    sys.path.insert(0, os.getcwd())
    import broll_spec

    windows = json.loads(Path("plan.json").read_text(encoding="utf8"))["windows"]
    extend = float(os.environ.get("BROLL_EXTEND", DEFAULT_EXTEND))
    fitted, warnings = [], []
    for name, clips in broll_spec.CLIPS.items():
        if name not in windows:
            warnings.append(f"janela '{name}' não existe no plano")
            continue
        clips_in_window, window_warnings = fit_window(name, clips, broll_spec.FILES, window_span(name, windows, extend), duration_of)
        fitted += clips_in_window
        warnings += window_warnings
    Path("broll_fit.json").write_text(json.dumps(fitted, ensure_ascii=False, indent=0), encoding="utf8")
    print(f"{len(fitted)} clipes em {len(broll_spec.CLIPS)} janelas -> broll_fit.json")
    for warning in warnings:
        print("AVISO", warning)


if __name__ == "__main__":
    main()
