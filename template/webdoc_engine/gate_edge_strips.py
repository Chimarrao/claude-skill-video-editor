#!/usr/bin/env python3
"""Gate de borda: acusa a barra da máquina virtual (ou de outra janela) sobrando no topo ou no pé do clipe.

Quem grava um sistema dentro de uma máquina virtual em tela cheia deixa aparecer, em poucos pixels da borda, a barra
do programa. Na miniatura ninguém vê; em tela cheia, no vídeo pronto, vê.

Uso:
  python3 gate_edge_strips.py                 confere todos os clipes do plano
  python3 gate_edge_strips.py --fix LETRA INÍCIO FIM NOVO_NOME
      recorta a borda desse trecho da fonte e grava Assets/videos/NOVO_NOME.mp4 (o trecho começa em 0 s no novo arquivo)
Saída: 0 = ok · 1 = há clipe com faixa. Exceções, depois de olhar: EDGE_OK = {"LETRA": [(início, fim)]} no blocks.py.
"""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import gate_static_clips
import origins
import project

# Tamanho em que os quadros são medidos: Full HD, porque a faixa tem poucos pixels
WIDTH, HEIGHT = 1920, 1080
# Altura máxima da faixa: mais que isso já é barra de tarefas do próprio sistema
MAX_STRIP = 10
# Largura da faixa, em parte da tela: menor é ícone; a tela toda é painel ou fundo do próprio sistema
MIN_SPAN, MAX_SPAN = 0.2, 0.93
# Diferença de cinza entre a faixa e a imagem que conta como degrau
CONTRAST = 25
# Falha tolerada no degrau, em pixels: a barra da máquina virtual tem botões e divisórias
MAX_GAP = 12
# Pontos do clipe conferidos, em parte da duração; a faixa precisa estar em todos
SAMPLES = (0.15, 0.5, 0.85)
# Pixels cortados de cada borda pelo --fix e a largura que mantém a proporção de 16:9
TRIM = 10
# Qualidade do trecho recortado (CRF do x264): perda que não se nota
CRF = 15


def read_frame(path, second):
    """Um quadro em tons de cinza, no tamanho de medição.

    Args:
        path (Path): O vídeo.
        second (float): Instante, em segundos.

    Returns:
        ndarray: Imagem de HEIGHT por WIDTH.
    """
    command = ["ffmpeg", "-v", "error", "-ss", str(second), "-i", str(path), "-frames:v", "1",
               "-vf", f"scale={WIDTH}:{HEIGHT},format=gray", "-f", "rawvideo", "-"]
    raw = subprocess.run(command, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(HEIGHT, WIDTH).astype(int)


def longest_run(marks, max_gap):
    """Maior sequência de marcas numa linha, tolerando falhas pequenas.

    Args:
        marks (ndarray): Verdadeiro onde há marca.
        max_gap (int): Falha máxima, em pixels, dentro da mesma sequência.

    Returns:
        int: Comprimento da maior sequência.
    """
    positions = np.flatnonzero(marks)
    if not len(positions):
        return 0
    breaks = np.flatnonzero(np.diff(positions) > max_gap)
    starts = positions[np.concatenate(([0], breaks + 1))]
    ends = positions[np.concatenate((breaks, [len(positions) - 1]))]
    return int((ends - starts).max()) + 1


def strip_height(frame):
    """Altura da faixa estranha encostada na primeira linha da imagem.

    A faixa termina num degrau reto de cor, paralelo à borda. Painel do próprio sistema também tem degrau, mas vai de ponta a ponta.

    Args:
        frame (ndarray): Imagem em cinza. Para o pé da tela, passe a imagem de cabeça para baixo.

    Returns:
        int: Altura em pixels, ou 0 se não há faixa.
    """
    steps = [np.abs(frame[height + 1] - frame[height - 2]) > CONTRAST for height in range(2, MAX_STRIP + 1)]
    spans = [longest_run(step, MAX_GAP) / WIDTH for step in steps]
    # O degrau do painel aparece borrado também nas linhas vizinhas: elas saem junto
    panel = [index for index, span in enumerate(spans) if span > MAX_SPAN]
    candidates = {index: span for index, span in enumerate(spans) if all(abs(index - other) > 1 for other in panel)}
    widest = max(candidates, key=candidates.get, default=None)
    return widest + 2 if widest is not None and candidates[widest] >= MIN_SPAN else 0


def find_strips(path, start, end):
    """Faixas que ficam na borda durante o trecho inteiro.

    Args:
        path (Path): O vídeo.
        start (float): Começo do trecho, em segundos da fonte.
        end (float): Fim do trecho.

    Returns:
        dict[str, int]: Altura em pixels por borda ("topo", "pé"); vazio se está limpo.
    """
    frames = [read_frame(path, start + (end - start) * part) for part in SAMPLES]
    found = {"topo": min(map(strip_height, frames)), "pé": min(strip_height(frame[::-1]) for frame in frames)}
    return {edge: height for edge, height in found.items() if height}


def clip_strips(clip, sources):
    """Faixas de um clipe do plano.

    Args:
        clip (dict): Clipe do plano.
        sources (dict): ID do vídeo por letra.

    Returns:
        dict[str, int]: O mesmo que find_strips.
    """
    return find_strips(project.find_source(sources[clip["src"]]), clip["in"], clip["out"])


def trim_edges(source, start, end, name):
    """Recorta as bordas de um trecho da fonte e grava como fonte nova.

    Args:
        source (Path): O vídeo.
        start (float): Começo, em segundos.
        end (float): Fim.
        name (str): Nome do arquivo novo, sem extensão; é o que vai no SRC do blocks.py.
    """
    crop_height = HEIGHT - 2 * TRIM
    crop_width = round(crop_height * WIDTH / HEIGHT / 2) * 2
    target = project.VIDEO_DIR / "Assets" / "videos" / f"{name}.mp4"
    video_filter = f"crop={crop_width}:{crop_height},scale={WIDTH}:{HEIGHT}:flags=lanczos"
    subprocess.run(["ffmpeg", "-v", "error", "-n", "-ss", str(start), "-t", str(end - start),
                    "-i", str(source), "-an", "-vf", video_filter, "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", str(CRF), "-pix_fmt", "yuv420p", str(target)], check=True)
    print(f"gravado {target.name}: em blocks.py, SRC ganha '{name}' e os segundos passam a contar de {start:g} s")


def main():
    """Confere o plano, ou recorta um trecho com --fix.

    Returns:
        int: Código de saída do gate.
    """
    import blocks

    if "--fix" in sys.argv:
        letter, start, end, name = sys.argv[sys.argv.index("--fix") + 1:][:4]
        trim_edges(project.find_source(blocks.SRC[letter]), float(start), float(end), name)
        origins.register(name, blocks.SRC[letter])
        return 0
    allowed = getattr(blocks, "EDGE_OK", {})
    clips = project.read_json(project.ANIMATION_DIR / "plan.json")["clips"]
    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(lambda clip: clip_strips(clip, blocks.SRC), clips))
    failures = 0
    for number, (clip, strips) in enumerate(zip(clips, found), start=1):
        if strips and not gate_static_clips.is_accepted(clip, allowed):
            failures += 1
            where = ", ".join(f"{edge} {height}px" for edge, height in strips.items())
            print(f"  !! g{number:02d} {clip['t']:.1f}s fonte {clip['src']} {clip['in']:.0f}-{clip['out']:.0f}s: faixa ({where})")
    print(f"GATE BORDA: {failures} reprovado(s), usar --fix" if failures else "GATE BORDA: ok")
    return 1 if failures else 0


if __name__ == "__main__":
    project.run_cli(main)
