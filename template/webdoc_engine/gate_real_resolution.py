#!/usr/bin/env python3
"""Gate de resolução real: acusa B-roll que está em 1080p só no nome, ampliado de 720p ou menos.

A altura do arquivo não basta: quem grava em 720p e publica em 1080p entrega um arquivo de 1920x1080 sem detalhe novo.
A prova é reduzir o quadro e ampliar de volta. Se ele já era ampliado, passar por 720p quase não muda nada; se é 1080p mesmo, o detalhe
fino se perde. O erro em 720p é comparado com o erro em 480p, para a medida não depender de a tela ter muito ou pouco texto.

Calibrado em 30 vídeos, cada um comparado com ele mesmo ampliado de 720p e de 480p e recomprimido:
    1080p de verdade     720/480 de 0,49 a 0,74      480/360 de 0,66 a 0,87
    ampliado de 720p     720/480 de 0,36 a 0,45
    ampliado de 480p                                 480/360 de 0,51 a 0,71 (só um acima de 0,66)
Não distingue 900p de 1080p: a diferença é pequena demais depois da compressão.

Exceção (só existe em baixa): `LOWRES_OK = {letra ou ID: motivo}` no blocks.py, a mesma do gate_broll_quality.py.

Uso:
  gate_real_resolution.py [segundos] [--all]  confere os clipes do plano; --all mostra a medida de cada um
  gate_real_resolution.py --file VÍDEO...     confere arquivos recém-baixados, antes de escolher os trechos
Saída: 0 = ok · 1 = há clipe ampliado · 2 = faltou tempo, rodar de novo (o que já foi medido fica guardado)
"""

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median

import cv2
import numpy as np

import gate_edge_strips
import project

# Pontos medidos em cada clipe, em parte da duração
SAMPLES = (0.15, 0.5, 0.85)
# Pontos medidos num arquivo inteiro: mais, porque ele pode misturar tela cheia, abertura e entrevista
FILE_SAMPLES = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
# Alturas pelas quais o quadro passa
HEIGHTS = (360, 480, 720)
# Abaixo destas razões entre os erros, o quadro foi ampliado daquela altura (meio do vão entre os dois grupos da calibração)
MIN_RATIO_720, MIN_RATIO_480 = 0.47, 0.64
# Erro mínimo em 360p para dar para medir: tela lisa ou escura não tem detalhe que prove nada
MIN_DETAIL = 1.5
# Medidas já feitas, por vídeo e trecho: medir de novo só o que mudou no plano
CACHE_FILE = project.ANIMATION_DIR / "resolucao_real.json"


def roundtrip_error(frame, height):
    """Quanto o quadro perde ao ser reduzido para uma altura e ampliado de volta.

    Args:
        frame (ndarray): Quadro em cinza.
        height (int): Altura intermediária, em pixels.

    Returns:
        float: Erro médio quadrático, em níveis de cinza.
    """
    full_height, full_width = frame.shape
    small = cv2.resize(frame, (round(full_width * height / full_height), height), interpolation=cv2.INTER_AREA)
    restored = cv2.resize(small, (full_width, full_height), interpolation=cv2.INTER_CUBIC)
    return float(np.sqrt(np.mean((frame - restored) ** 2)))


def measure(frames):
    """Razões de detalhe de um conjunto de quadros.

    Args:
        frames (list): Quadros em cinza, em Full HD.

    Returns:
        Optional[tuple[float, float]]: Medianas de 720/480 e de 480/360, ou None se nenhum quadro tem detalhe para medir.
    """
    ratios = []
    for frame in frames:
        low, middle, high = (roundtrip_error(frame.astype(np.float32), height) for height in HEIGHTS)
        if low >= MIN_DETAIL:
            ratios.append((high / middle, middle / low))
    return (median(ratio[0] for ratio in ratios), median(ratio[1] for ratio in ratios)) if ratios else None


def upscaled_from(ratios):
    """Altura de que o vídeo parece ter sido ampliado.

    Args:
        ratios (Optional[tuple]): O resultado de measure.

    Returns:
        Optional[int]: 480 ou 720, ou None se é Full HD de verdade ou não deu para medir.
    """
    if ratios is None:
        return None
    if ratios[1] < MIN_RATIO_480:
        return 480
    return 720 if ratios[0] < MIN_RATIO_720 else None


def measure_span(path, start, end, samples=SAMPLES):
    """Mede um trecho de um vídeo.

    Args:
        path (Path): O vídeo.
        start (float): Começo, em segundos.
        end (float): Fim.
        samples (tuple): Pontos medidos, em parte da duração.

    Returns:
        Optional[tuple[float, float]]: O mesmo que measure.
    """
    return measure([gate_edge_strips.read_frame(path, start + (end - start) * part) for part in samples])


def describe(ratios):
    """Medidas em texto, para o relatório.

    Args:
        ratios (Optional[tuple]): O resultado de measure.

    Returns:
        str: As duas razões, ou o aviso de que não deu para medir.
    """
    return "sem detalhe para medir, conferir a olho" if ratios is None else f"720/480 {ratios[0]:.2f} · 480/360 {ratios[1]:.2f}"


def check_files(paths):
    """Confere arquivos inteiros.

    Args:
        paths (list): Caminhos dos vídeos.

    Returns:
        int: 1 se algum foi ampliado.
    """
    failed = 0
    for path in map(Path, paths):
        height = project.video_height(path)
        ratios = measure_span(path, 0, project.media_duration(path), FILE_SAMPLES)
        origin = height if height < gate_edge_strips.HEIGHT else upscaled_from(ratios)
        failed += bool(origin)
        print(f"  {'!!' if origin else 'ok'} {path.name}: {f'na verdade {origin}p, ' if origin else ''}{describe(ratios)}")
    return 1 if failed else 0


def measure_clips(clips, sources, deadline):
    """Mede os clipes que ainda não estão guardados, até acabar o tempo.

    Args:
        clips (list): Clipes do plano.
        sources (dict): ID do vídeo por letra.
        deadline (float): Instante de time.monotonic em que para de começar clipes novos.

    Returns:
        list: Uma medida por clipe; os que não deu tempo de medir ficam com False.
    """
    known = project.read_json(CACHE_FILE, {})

    def measure_clip(clip):
        """Mede um clipe, ou usa a medida guardada.

        Args:
            clip (dict): Clipe do plano.

        Returns:
            Optional[tuple]: O mesmo que measure, ou False se acabou o tempo.
        """
        path = project.find_source(sources[clip["src"]])
        # O tamanho entra na chave: arquivo trocado com o mesmo nome é medido de novo
        key = f"{sources[clip['src']]} {path.stat().st_size} {clip['in']}-{clip['out']}"
        if key not in known:
            if time.monotonic() > deadline:
                return False
            known[key] = measure_span(path, clip["in"], clip["out"])
        return known[key]

    with ThreadPoolExecutor(3) as pool:
        measures = list(pool.map(measure_clip, clips))
    project.write_json(CACHE_FILE, known)
    return measures


def check_plan(budget):
    """Confere todos os clipes do plano.

    Args:
        budget (float): Segundos disponíveis.

    Returns:
        int: 1 se algum foi ampliado e não está nas exceções; 2 se faltou tempo.
    """
    import blocks

    clips = project.read_json(project.ANIMATION_DIR / "plan.json")["clips"]
    accepted = getattr(blocks, "LOWRES_OK", {})
    measures = measure_clips(clips, blocks.SRC, time.monotonic() + budget)
    failed = 0
    for number, (clip, ratios) in enumerate(zip(clips, measures), start=1):
        if ratios is False:
            continue
        origin = upscaled_from(ratios)
        bad = bool(origin) and clip["src"] not in accepted and blocks.SRC[clip["src"]] not in accepted
        failed += bad
        if bad or ratios is None or "--all" in sys.argv:
            span = f"g{number:02d} {clip['t']:.1f}s fonte {clip['src']} {clip['in']:.0f}-{clip['out']:.0f}s"
            print(f"  {'!!' if bad else 'ok'} {span}: {f'ampliado de {origin}p, ' if origin else ''}{describe(ratios)}")
    missing = measures.count(False)
    if failed:
        print(f"GATE RESOLUÇÃO REAL: {failed} reprovado(s), trocar a fonte")
        return 1
    print(f"GATE RESOLUÇÃO REAL: faltam {missing} clipe(s)" if missing else "GATE RESOLUÇÃO REAL: ok")
    return 2 if missing else 0


def main():
    """Confere os arquivos pedidos com --file, ou o plano.

    Returns:
        int: Código de saída do gate.
    """
    cv2.setNumThreads(1)
    if "--file" in sys.argv:
        return check_files(sys.argv[sys.argv.index("--file") + 1 :])
    return check_plan(next((float(value) for value in sys.argv[1:] if value.isdigit()), float("inf")))


if __name__ == "__main__":
    project.run_cli(main)
