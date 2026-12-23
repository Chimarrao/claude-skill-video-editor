#!/usr/bin/env python3
"""Folhas de contato dos clipes de B-roll escolhidos: 5 quadros por clipe, para olhar antes do render.

O classificador automático não vê tudo: página de vídeo dentro do desktop, quadro preto, janelinha minúscula, câmera filmando monitor.
Uso, em animacao/: clip_sheets.py      -> qa/clips_sheet_NN.png, com 6 clipes por folha
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.media import duration_of, grab_frame, grid_sheet  # noqa: E402

# Clipes por folha e quadros por clipe
CLIPS_PER_SHEET = 6
# Quadros conferidos de cada clipe
FRAMES_PER_CLIP = 5
# Tamanho de cada quadro na folha
WIDTH, HEIGHT = 384, 216


def clip_caption(number, clip):
    """Legenda do clipe: número, arquivo, trecho da fonte, velocidade e instante no vídeo.

    Args:
        number (int): Número do clipe.
        clip (dict): Clipe do plano.

    Returns:
        str: A legenda.
    """
    name = Path(clip["file"]).name[:44]
    return f"#{number} {name} {clip['in']:.0f}-{clip['out']:.0f}s x{clip['speed']} @ {clip['t_start']:.0f}s"


def clip_cells(number, clip, proxy):
    """Células de um clipe; a legenda vai só na primeira. Sem o vídeo reduzido, saem vazias.

    Args:
        number (int): Número do clipe.
        clip (dict): Clipe do plano.
        proxy (Path): Versão leve do clipe.

    Returns:
        list: Pares (imagem, legenda).
    """
    length = duration_of(proxy) if proxy.exists() else 0
    cells = []
    for index in range(FRAMES_PER_CLIP):
        frame = grab_frame(proxy, length * (index + 0.5) / FRAMES_PER_CLIP, WIDTH, HEIGHT) if length else None
        cells.append((frame, clip_caption(number, clip) if index == 0 else ""))
    return cells


def main(project_dir=None):
    """Gera todas as folhas do projeto.

    Args:
        project_dir (Path): Pasta do projeto.
    """
    project_dir = Path(project_dir or Path.cwd())
    clips = json.loads((project_dir / "src/scenes/broll.json").read_text(encoding="utf8"))
    output = project_dir / "qa"
    output.mkdir(exist_ok=True)
    for old_sheet in output.glob("clips_sheet_*.png"):
        old_sheet.unlink()
    for first in range(0, len(clips), CLIPS_PER_SHEET):
        cells = []
        for offset, clip in enumerate(clips[first : first + CLIPS_PER_SHEET]):
            number = first + offset + 1
            cells += clip_cells(number, clip, project_dir / f"src/videos/clip_{number:02d}.mp4")
        grid_sheet(cells, FRAMES_PER_CLIP, WIDTH, HEIGHT).save(output / f"clips_sheet_{first // CLIPS_PER_SHEET:02d}.png")
    print(f"{len(clips)} clipes → {output}/clips_sheet_*.png (OLHE cada folha)")


if __name__ == "__main__":
    main()
