#!/usr/bin/env python3
"""Gate de clipe parado: B-roll em que a imagem fica imóvel por tempo demais.

Uma tela gravada em que nada acontece parece foto. O gate olha cada clipe do plano a 2 quadros por segundo e mede, no tempo do
vídeo final (já com a velocidade), o maior trecho sem nenhuma mudança visível. O cursor andando sozinho não conta como movimento.

Exceção (a tela parada é o que a fala pede): `STATIC_OK = {'K': [(56, 66)]}` no blocks.py, em segundos da fonte.

Uso: gate_static_clips.py [--all]      --all mostra a medida de todos os clipes
"""

import sys
from concurrent.futures import ThreadPoolExecutor

import cv2

import gate_burned_text
import project

# Quadros analisados por segundo da fonte
SAMPLE_FPS = 2
# Tamanho em que os quadros são comparados
FRAME_SIZE = (320, 180)
# Diferença de cinza a partir da qual um pixel mudou
PIXEL_CHANGE = 14
# Parte da tela que precisa mudar para contar como movimento (o cursor ocupa bem menos)
MOVING_SHARE = 0.004
# Maior trecho imóvel aceito, em segundos do vídeo final
MAX_STILL = 3.0
# Clipe curto pode ficar parado até esta parte da própria duração
MAX_STILL_SHARE = 0.75


def longest_still(frames, step):
    """Maior trecho sem mudança, em segundos.

    Args:
        frames (list): Quadros em cinza, do mesmo tamanho, igualmente espaçados.
        step (float): Segundos do vídeo final entre dois quadros.

    Returns:
        float: A duração do maior trecho imóvel.
    """
    longest = current = 0
    for reference, frame in zip(frames, frames[1:]):
        moved = (cv2.absdiff(reference, frame) > PIXEL_CHANGE).mean() >= MOVING_SHARE
        current = 0 if moved else current + 1
        longest = max(longest, current)
    return round(longest * step, 1)


def measure_clip(clip, sources):
    """Mede um clipe do plano.

    Args:
        clip (dict): Clipe do plano.
        sources (dict): ID do vídeo por letra.

    Returns:
        float: Maior trecho imóvel, em segundos do vídeo final.
    """
    path = project.find_source(sources[clip["src"]])
    frames = [
        cv2.cvtColor(cv2.resize(frame, FRAME_SIZE, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        for _, frame in gate_burned_text.read_frames(path, clip["in"], clip["out"], SAMPLE_FPS)
    ]
    return longest_still(frames, 1 / SAMPLE_FPS / clip["speed"])


def is_static(still, duration):
    """True se o clipe fica parado além do limite.

    Args:
        still (float): Maior trecho imóvel, em segundos.
        duration (float): Duração do clipe, em segundos.

    Returns:
        bool: True se reprova.
    """
    return still > min(MAX_STILL, duration * MAX_STILL_SHARE)


def is_accepted(clip, exceptions):
    """True se o trecho está todo dentro de uma exceção declarada.

    Args:
        clip (dict): Clipe do plano.
        exceptions (dict): Trechos aceitos por letra.

    Returns:
        bool: True se foi aceito.
    """
    return any(start <= clip["in"] and clip["out"] <= stop for start, stop in exceptions.get(clip["src"], []))


def main():
    """Mede todos os clipes do plano.

    Returns:
        int: 1 se algum reprovar.
    """
    import blocks

    clips = project.read_json(project.ANIMATION_DIR / "plan.json")["clips"]
    exceptions = getattr(blocks, "STATIC_OK", {})
    cv2.setNumThreads(1)
    with ThreadPoolExecutor(4) as pool:
        stills = list(pool.map(lambda clip: measure_clip(clip, blocks.SRC), clips))
    failed = 0
    for number, (clip, still) in enumerate(zip(clips, stills), start=1):
        bad = is_static(still, clip["dur"]) and not is_accepted(clip, exceptions)
        failed += bad
        if bad or "--all" in sys.argv:
            print(f"  {'!!' if bad else 'ok'} g{number:02d} {clip['t']:.1f}s fonte {clip['src']} {clip['in']:.0f}-{clip['out']:.0f}s: parado {still:.1f}s de {clip['dur']:.1f}s")
    print(f"GATE CLIPE PARADO: {failed} reprovado(s)" if failed else "GATE CLIPE PARADO: ok")
    return 1 if failed else 0


if __name__ == "__main__":
    project.run_cli(main)
