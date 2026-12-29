#!/usr/bin/env python3
"""Põe a gravação de um sistema real na moldura do canal, com a versão do programa e do sistema embaixo.

Uso: frame_recording.py <gravação.mp4> [--output ARQUIVO] [--natural]

A gravação nunca ocupa a tela toda: entra com os cantos arredondados, sem borda, sobre o fundo do canal. Os textos saem só do
<gravação>.json que o robô gravou na própria máquina filmada; nada é digitado à mão, e sem esse arquivo o script para.
O resultado vai para Assets/videos com o dobro da duração, porque tela entra a 2x no vídeo (`--natural` mantém o tempo real).
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

import project

# Moldura dentro do palco de 1280x720: esquerda, topo, largura e altura (livra o avatar no canto inferior direito)
FRAME = (141, 26, 998, 562)
# Saída em 1920x1080: 1,5 vez o palco
SCALE = 1.5
# Raio dos cantos, em pixels do palco
CORNER = 12
# Animação da chamada: quadros por segundo e quantidade de quadros (o último fica parado até o fim)
TEXT_FPS, TEXT_FRAMES = 30, 36
# Quadros por segundo da gravação e do resultado
SOURCE_FPS, OUTPUT_FPS = 60, 30


def upstream_version(package_version):
    """Versão do programa sem a parte da distro: `2:4.0.4-9ubuntu1` vira `4.0.4`, e `3.2.2ubuntu0.1` vira `3.2.2`.

    Args:
        package_version (str): Versão do pacote.

    Returns:
        str: A versão que o programa mostra.
    """
    return re.split(r"[-+~]|ubuntu|mint", re.sub(r"^\d+:", "", package_version))[0]


def captions(facts):
    """Textos da chamada, a partir do que a máquina filmada informou.

    Args:
        facts (dict): O JSON do robô: program, version, system, interface e kernel.

    Returns:
        tuple: Programa com a versão, primeira linha e segunda linha.
    """
    missing = [name for name in ("program", "version", "system", "interface", "kernel") if not facts.get(name)]
    if missing:
        raise project.ProjectError(f"a gravação não informou: {', '.join(missing)} (gravar de novo; não escrever à mão)")
    kernel = facts["kernel"].removesuffix("-generic")
    return f"{facts['program']} {upstream_version(facts['version'])}", f"Rodando no {facts['system']}", f"{facts['interface']}, kernel {kernel}"


def default_output(facts):
    """Nome no padrão das gravações próprias, que o gate de texto reconhece.

    Args:
        facts (dict): O JSON do robô.

    Returns:
        Path: O arquivo em Assets/videos.
    """
    program = facts["program"]
    return project.VIDEO_DIR / "Assets" / "videos" / f"gravacao_real_de_{re.sub(r'[^a-z0-9]+', '_', program.lower())} - Sistema real, {program}.mp4"


def corner_mask(path, size, radius):
    """Máscara branca com os cantos arredondados, para recortar a gravação.

    Args:
        path (Path): Onde gravar.
        size (tuple): Largura e altura.
        radius (int): Raio dos cantos.
    """
    # Desenhada no dobro e reduzida, para a curva sair lisa
    mask = Image.new("L", (size[0] * 2, size[1] * 2))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] * 2 - 1, size[1] * 2 - 1), radius * 2, fill=255)
    mask.resize(size, Image.LANCZOS).save(path)


def seconds_of(path):
    """Duração de um vídeo.

    Args:
        path (Path): O vídeo.

    Returns:
        float: Segundos.
    """
    command = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]
    return float(subprocess.run(command, capture_output=True, text=True, check=True).stdout)


def filter_graph(natural):
    """Montagem do ffmpeg: fundo com a chamada, gravação recortada por cima e a velocidade de saída.

    Args:
        natural (bool): True para manter o tempo real.

    Returns:
        str: O filtro.
    """
    left, top, width, height = (round(value * SCALE) for value in FRAME)
    pace = "" if natural else "setpts=2*PTS,"
    return (
        f"[1:v]fps={SOURCE_FPS},scale={width}:{height}:flags=lanczos,format=yuva444p[screen];"
        f"[2:v]loop=-1:1,fps={SOURCE_FPS},format=gray[mask];[screen][mask]alphamerge=shortest=1[window];"
        f"[0:v]fps={SOURCE_FPS},tpad=stop_mode=clone:stop=-1[ground];[ground][window]overlay={left}:{top}:shortest=1,{pace}fps={OUTPUT_FPS},format=yuv420p[out]"
    )


def frame(recording, output, natural=False):
    """Monta o vídeo com a moldura.

    Args:
        recording (Path): Gravação do robô, com o .json ao lado.
        output (Path): Vídeo de saída.
        natural (bool): True para manter o tempo real.
    """
    facts = json.loads(recording.with_suffix(".json").read_text(encoding="utf8"))
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        # O env.sh acha o node, o puppeteer e o Chrome
        script = 'source ./env.sh; export CHROME NODE_PATH; exec node engine/frame_recording.mjs "$@"'
        result = subprocess.run(["bash", "-c", script, "moldura", str(folder), str(TEXT_FPS), str(TEXT_FRAMES), *captions(facts)], cwd=project.ANIMATION_DIR, capture_output=True, text=True)
        if result.returncode:
            raise project.ProjectError(result.stdout + result.stderr)
        corner_mask(folder / "mask.png", (round(FRAME[2] * SCALE), round(FRAME[3] * SCALE)), round(CORNER * SCALE))
        output.parent.mkdir(parents=True, exist_ok=True)
        inputs = ["-framerate", str(TEXT_FPS), "-i", str(folder / "%03d.png"), "-i", str(recording), "-i", str(folder / "mask.png")]
        length = seconds_of(recording) * (1 if natural else 2)
        encoder = ["-t", f"{length:.2f}", "-an", "-c:v", "libx264", "-crf", "14", "-preset", "medium", "-movflags", "+faststart"]
        subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", filter_graph(natural), "-map", "[out]", *encoder, str(output)], check=True)


def main():
    """Linha de comando.

    Returns:
        int: Código de saída.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("recording", type=Path, help="gravação do sistema real, com o .json ao lado")
    parser.add_argument("--output", type=Path, help="arquivo de saída (padrão: Assets/videos/gravacao_real_de_PROGRAMA...)")
    parser.add_argument("--natural", action="store_true", help="mantém o tempo real em vez de dobrar a duração")
    options = parser.parse_args()
    try:
        details = options.recording.with_suffix(".json")
        if not details.exists():
            raise project.ProjectError(f"falta {details.name}: a versão na tela só vale se vier da máquina filmada")
        output = options.output or default_output(json.loads(details.read_text(encoding="utf8")))
        frame(options.recording, output, options.natural)
    except project.ProjectError as error:
        print(f"PAROU: {error}", file=sys.stderr)
        return 1
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
