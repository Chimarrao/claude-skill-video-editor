#!/usr/bin/env python3
"""Gate de clipes parados: trecho de B-roll a 1x, longo e com pouco movimento deve ir a 2x ou ser trocado.

Mede o movimento de cada trecho do capcut_spec.json (diferença média entre quadros a 2 por segundo, 64x36, cinza).
Uso, em animacao/: gate_slow_clips.py [capcut_spec.json] [--thr 1.6] [--min-dur 6] [--strict] [--allow item1,item2]
Só avisa; com --strict (como o run_gates.sh chama) sai com erro, também se um vídeo da receita não existir.
--allow libera clipes parados de propósito, pelo nome que aparece no relatório.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

# Tamanho do quadro reduzido usado na medição
SAMPLE_WIDTH, SAMPLE_HEIGHT = 64, 36
# Valor devolvido quando não há quadros suficientes para medir: conta como "em movimento"
UNKNOWN_MOTION = 99.0
# Trecho máximo medido, em segundos da fonte
MAX_MEASURED = 40


def mean_motion(raw, frame_size=SAMPLE_WIDTH * SAMPLE_HEIGHT):
    """Diferença média entre quadros vizinhos (0-255), a partir de quadros cinza crus.

    Args:
        raw (bytes): Quadros em cinza, um depois do outro.
        frame_size (int): Bytes por quadro.

    Returns:
        float: A diferença média.
    """
    frames = [raw[index : index + frame_size] for index in range(0, len(raw) - frame_size + 1, frame_size)]
    if len(frames) < 2:
        return UNKNOWN_MOTION
    differences = [sum(abs(first - second) for first, second in zip(before, after)) / frame_size for before, after in zip(frames, frames[1:])]
    return sum(differences) / len(differences)


def measure(path, start, duration):
    """Movimento médio de um trecho de vídeo.

    Args:
        path (Path): Caminho do arquivo.
        start (float): Início, em segundos.
        duration (float): Duração, em segundos.

    Returns:
        float: O movimento médio.
    """
    command = ["ffmpeg", "-v", "error", "-ss", f"{start:.2f}", "-t", f"{duration:.2f}", "-i", path]
    command += ["-vf", f"fps=2,scale={SAMPLE_WIDTH}:{SAMPLE_HEIGHT},format=gray", "-f", "rawvideo", "-"]
    return mean_motion(subprocess.run(command, capture_output=True).stdout)


def main(arguments=None):
    """Mede os clipes a 1x e avisa dos parados. Devolve o código de saída.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        int: 1 se algum clipe reprovar.
    """
    parser = argparse.ArgumentParser(description="Avisa de clipes de B-roll parados")
    parser.add_argument("spec", nargs="?", default="capcut_spec.json")
    parser.add_argument("--thr", type=float, default=1.6, help="movimento abaixo do qual o trecho é parado")
    parser.add_argument("--min-dur", type=float, default=6.0)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--allow", default="", help="clipes parados de propósito, separados por vírgula")
    options = parser.parse_args(arguments)
    allowed = {name for name in options.allow.split(",") if name}
    slow = missing = 0
    for clip in json.loads(Path(options.spec).read_text(encoding="utf8"))["clips"]:
        speed = clip.get("speed") or 1.0
        duration = (clip["out"] - clip["in"]) / speed
        if not Path(clip["file"]).exists():
            missing += 1
            print(f"AVISO arquivo não encontrado: {clip['file']}")
            continue
        if speed > 1.0 or duration < options.min_dur:
            continue
        motion = measure(clip["file"], clip["in"], min(duration * speed, MAX_MEASURED))
        label = clip.get("item") or Path(clip["file"]).name[:30]
        is_slow = motion < options.thr and label not in allowed
        slow += is_slow
        advice = "  → parado: acelere para 2x ou troque o trecho" if is_slow else ""
        print(f"{'AVISO' if is_slow else 'ok   '} {label:28s} {duration:5.1f}s mov={motion:.2f}{advice}")
    print(f"\n{slow} clipe(s) parado(s) a 1x" if slow else "\nsem clipes parados a 1x")
    return 1 if (slow or missing) and options.strict else 0


if __name__ == "__main__":
    sys.exit(main())
