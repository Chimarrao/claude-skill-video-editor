#!/usr/bin/env python3
"""Monta as partes do overlay a partir de trechos já renderizados (seg_<inicio>_<fim>.mov), sem recodificar.

Uso: assemble.py <pasta dos trechos> <pasta de saída> <quadros> [<quadros> ...] [--filler filler.mov]
  <quadros>  duração, em quadros, de cada parte; aceita "NxQ" para repetir (ex.: 11x720)
  --filler   vídeo transparente que preenche os quadros sem trecho (padrão: filler.mov na pasta de saída)

Só contam trechos terminados, isto é, com um arquivo .done ao lado. Parte pronta é pulada na próxima chamada.
"""

import argparse
import re
import subprocess
from pathlib import Path

# Quadros por segundo
FPS = 30
# Quadros seguidos que o filler aguenta antes de recomeçar
FILLER_FRAMES = 990


def parse_counts(values):
    """Expande "11x720" em onze partes de 720 quadros.

    Args:
        values (list): Contagens, como 11x720.

    Returns:
        list: Quadros de cada parte.
    """
    counts = []
    for value in values:
        repeat, _, frames = value.rpartition("x")
        counts += [int(frames)] * int(repeat or 1)
    return counts


def finished_segments(folder):
    """Trechos terminados: (primeiro quadro, último quadro, arquivo).

    Args:
        folder (Path): Pasta.

    Returns:
        list: Os trechos.
    """
    segments = []
    for marker in sorted(Path(folder).glob("seg_*.mov.done")):
        first, last = map(int, re.match(r"seg_(\d+)_(\d+)\.mov", marker.name).groups())
        segments.append((first, last, marker.with_suffix("")))
    return segments


def frame_runs(first, end, segments, filler):
    """Sequências contínuas [arquivo, quadro inicial, quadro final exclusivo] que cobrem os quadros de `first` a `end`.

    Args:
        first (int): Primeiro quadro.
        end (int): Quadro final, exclusivo.
        segments (list): Segmentos.
        filler (Path): Vídeo usado onde falta trecho.

    Returns:
        list: As sequências.
    """
    runs = []
    for frame in range(first, end):
        covering = next(((path, frame - start) for start, last, path in segments if start <= frame <= last), None)
        if covering is None:
            if runs and runs[-1][0] == filler and runs[-1][2] < FILLER_FRAMES:
                runs[-1][2] += 1
            else:
                runs.append([filler, 0, 1])
            continue
        path, offset = covering
        if runs and runs[-1][0] == path and runs[-1][2] == offset:
            runs[-1][2] = offset + 1
        else:
            runs.append([path, offset, offset + 1])
    return runs


def concat_list(runs):
    """Texto da lista de concatenação do ffmpeg; as margens evitam pegar o quadro vizinho.

    Args:
        runs (list): Resultado de frame_runs.

    Returns:
        str: O texto.
    """
    lines = []
    for path, first, end in runs:
        lines += [f"file '{path}'", f"inpoint {first / FPS + 0.0002 if first else 0:.6f}", f"outpoint {(end - 0.5) / FPS:.6f}"]
    return "\n".join(lines) + "\n"


def packet_count(path):
    """Quantidade de quadros de um vídeo.

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        int: Quadros.
    """
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(path)]
    return int(subprocess.check_output(command).decode().strip().rstrip(","))


def main(arguments=None):
    """Monta as partes que faltam e confere a quantidade de quadros de cada uma.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    parser = argparse.ArgumentParser(description="Monta as partes do overlay")
    parser.add_argument("segments", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("counts", nargs="+")
    parser.add_argument("--filler", type=Path)
    options = parser.parse_args(arguments)
    segments = finished_segments(options.segments.resolve())
    output = options.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    filler = (options.filler or output / "filler.mov").resolve()
    first = 0
    for index, count in enumerate(parse_counts(options.counts)):
        done = output / f"part_{index}.done"
        if not done.exists():
            list_file, part = output / f"list_{index}.txt", output / f"part_{index}.mov"
            list_file.write_text(concat_list(frame_runs(first, first + count, segments, filler)), encoding="utf8")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", "-an", str(part)], check=True)
            frames = packet_count(part)
            if frames != count:
                raise SystemExit(f"parte {index}: {frames} quadros, esperados {count}")
            done.touch()
            print(f"parte {index}: {count} quadros", flush=True)
        first += count


if __name__ == "__main__":
    main()
