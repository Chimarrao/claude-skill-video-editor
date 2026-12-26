#!/usr/bin/env python3
"""Gate dos clipes: confere os trechos de B-roll escolhidos antes do render e do CapCut. Roda em animacao/.

Uso:  python gate_clips.py [--fit broll_fit.json]

 C1 texto de terceiros  palavra grande no quadro (legenda ou cartela do autor do vídeo)
 C2 corte de cena       transição dentro do trecho
 C3 quadro preto        dentro do trecho
 C4 volta no tempo      trecho que começa antes do fim do anterior, ou que se repete
 C5 emenda seca         salto grande entre trechos seguidos da mesma fonte (aviso)
 C6 bordas pretas       laterais pretas: precisa de zoom (CLIP_ZOOM) ou de outro trecho (aviso)

Sai com 1 se houver erro. Não substitui olhar as folhas do range_sheet.py.
"""

import argparse
import importlib
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

# Diferença entre quadros que conta como corte de cena
SCENE_CUT = 0.45
# Segundos nas pontas do trecho em que um corte é aceito
CUT_MARGIN = 0.3
# Palavra grande: altura mínima em relação ao quadro, confiança do OCR e quantidade de letras
MIN_WORD_HEIGHT, MIN_CONFIDENCE, MIN_LETTERS = 0.032, 70, 4
# Luminância de uma coluna preta e de um quadro escuro inteiro
BLACK_COLUMN, BLACK_FRAME = 12, 6
# Fração da largura em barras pretas; com zoom já aplicado o limite é menor
MAX_BARS, ZOOMED_FACTOR = 0.08, 0.35
# Salto na fonte, em segundos, que vale conferir
MAX_JUMP = 25
# Largura dos quadros extraídos, em pixels
FRAME_WIDTH = 1280


@dataclass
class Range:
    """Trecho de uma fonte usado no vídeo."""

    item: str
    file: str
    start: float
    end: float

    @property
    def source(self):
        """Nome curto da fonte.

        Returns:
            str: O nome.
        """
        return os.path.basename(self.file)[:14]

    def __str__(self):
        """Identificação nos avisos.

        Returns:
            str: O texto.
        """
        return f"{self.item} {self.source} {self.start:.1f}-{self.end:.1f}"


def run(command):
    """Roda um comando e captura a saída como texto.

    Args:
        command (list): Comando e argumentos.

    Returns:
        subprocess.CompletedProcess: O resultado.
    """
    return subprocess.run(command, capture_output=True, text=True)


def clip_zooms():
    """Ampliações do plan_data.py: {trecho do nome do arquivo: fator}.

    Returns:
        dict: As ampliações.
    """
    sys.path.insert(0, os.getcwd())
    try:
        return getattr(importlib.import_module("plan_data"), "CLIP_ZOOM", {})
    except (ImportError, OSError, SystemExit):
        return {}


def check_cuts(clip):
    """C2 e C3: cortes de cena e quadros pretos dentro do trecho.

    Args:
        clip (Range): O trecho.

    Returns:
        list: Os erros.
    """
    # o detector de preto vem antes: o select só deixa passar os quadros de corte
    filters = f"blackdetect=d=0.15:pic_th=0.97,select='gt(scene,{SCENE_CUT})',showinfo"
    length = clip.end - clip.start
    log = run(["ffmpeg", "-v", "info", "-ss", f"{clip.start:.2f}", "-t", f"{length:.2f}", "-i", clip.file, "-vf", filters, "-an", "-f", "null", "-"]).stderr
    errors = []
    for moment in map(float, re.findall(r"pts_time:([\d.]+)", log)):
        if CUT_MARGIN < moment < length - CUT_MARGIN:
            errors.append(f"C2 {clip}: corte de cena/transição em {clip.start + moment:.1f}s da fonte (efeito do autor original?)")
    for start, duration in re.findall(r"black_start:([\d.]+).*?black_duration:([\d.]+)", log):
        errors.append(f"C3 {clip}: quadro preto em {clip.start + float(start):.1f}s ({duration}s)")
    return errors


def side_bars(luminance):
    """Colunas pretas à esquerda e à direita do quadro.

    Args:
        luminance (numpy.ndarray): Brilho dos pixels, de 0 a 255.

    Returns:
        tuple: Colunas à esquerda e à direita.
    """
    dark = luminance.mean(axis=0) < BLACK_COLUMN
    return (dark.size, dark.size) if dark.all() else (int(np.argmin(dark)), int(np.argmin(dark[::-1])))


def big_words(tsv, height):
    """Palavras grandes e legíveis na saída do tesseract.

    Args:
        tsv (str): Saída do tesseract em colunas.
        height (int): Altura, em pixels.

    Returns:
        list: As palavras.
    """
    found = []
    for line in tsv.splitlines()[1:]:
        fields = line.split("\t")
        if len(fields) < 12 or not fields[11].strip():
            continue
        readable = float(fields[10]) >= MIN_CONFIDENCE and len(re.sub(r"\W", "", fields[11])) >= MIN_LETTERS
        if readable and int(fields[9]) >= MIN_WORD_HEIGHT * height:
            found.append(fields[11])
    return found


def sample_frames(clip):
    """Um quadro por segundo do trecho: (instante na fonte, arquivo do quadro).

    Args:
        clip (Range): O trecho.

    Yields:
        tuple: Instante e arquivo.
    """
    with tempfile.TemporaryDirectory() as folder:
        frame = Path(folder) / "frame.png"
        for number in range(int(clip.end - clip.start) + 1):
            moment = clip.start + 0.5 + number
            if moment >= clip.end - 0.2:
                break
            frame.unlink(missing_ok=True)
            run(["ffmpeg", "-y", "-v", "error", "-ss", f"{moment:.2f}", "-i", clip.file, "-frames:v", "1", "-vf", f"scale={FRAME_WIDTH}:-2", str(frame)])
            if frame.exists():
                yield moment, frame


def check_frames(clip, zoom):
    """C1 e C6, em um quadro por segundo. Devolve (erros, avisos).

    Args:
        clip (Range): O trecho.
        zoom (float): Ampliação.

    Returns:
        tuple: Erros e avisos.
    """
    errors, warnings = [], []
    limit = MAX_BARS * (1 if zoom == 1.0 else ZOOMED_FACTOR)
    for moment, frame in sample_frames(clip):
        luminance = np.asarray(Image.open(frame).convert("L"), dtype=np.float32)
        height, width = luminance.shape
        left, right = side_bars(luminance)
        if luminance.mean() > BLACK_FRAME and limit < (left + right) / width < 0.9:
            warnings.append(f"C6 {clip} @{moment:.1f}s: bordas pretas laterais ({left}+{right}px de {width}); zoom atual {zoom}")
        for word in big_words(run(["tesseract", str(frame), "-", "--psm", "11", "tsv"]).stdout, height):
            errors.append(f"C1 {clip} @{moment:.1f}s: texto grande '{word}' (legenda/título de terceiros?)")
    return errors, warnings


def check_sequence(clips):
    """C4 e C5: ordem dos trechos da mesma fonte. Devolve (erros, avisos).

    Args:
        clips (list): Os trechos.

    Returns:
        tuple: Erros e avisos.
    """
    errors, warnings, used = [], [], defaultdict(list)
    for before, after in zip(clips, clips[1:]):
        if before.file != after.file or before.item != after.item:
            continue
        if after.start < before.end - 0.05:
            errors.append(f"C4 {before.item}: volta no tempo ({before.end:.1f}s -> {after.start:.1f}s da fonte)")
        elif after.start - before.end > MAX_JUMP:
            warnings.append(f"C5 {before.item}: emenda seca, salto de {after.start - before.end:.0f}s na fonte ({before.end:.1f} -> {after.start:.1f}); confira as pontas")
    for clip in clips:
        for other in used[clip.file]:
            if clip.start < other.end - 0.05 and other.start < clip.end - 0.05:
                errors.append(f"C4 {clip.item} e {other.item}: o mesmo trecho da fonte repete ({clip.source} {clip.start:.1f}-{clip.end:.1f})")
        used[clip.file].append(clip)
    return errors, warnings


def inspect(clips, zooms):
    """Confere todos os trechos. Devolve (erros, avisos).

    Args:
        clips (list): Os trechos.
        zooms (dict): Ampliação por arquivo.

    Returns:
        tuple: Erros e avisos.
    """
    errors, warnings = [], []
    for clip in clips:
        zoom = next((factor for part, factor in zooms.items() if part in os.path.basename(clip.file)), 1.0)
        frame_errors, frame_warnings = check_frames(clip, zoom)
        errors += check_cuts(clip) + frame_errors
        warnings += frame_warnings
    order_errors, order_warnings = check_sequence(clips)
    return errors + order_errors, warnings + order_warnings


def main(arguments=None):
    """Confere o arquivo de trechos; devolve 1 se houver erro.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        int: 1 se houver erro.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fit", default="broll_fit.json", help="saída do fit_broll.py")
    options = parser.parse_args(arguments)
    if not Path(options.fit).exists():
        print(f"❌ falta {options.fit}: rode o fit_broll.py antes")
        return 1
    clips = [Range(*row[:4]) for row in json.loads(Path(options.fit).read_text(encoding="utf8"))]
    errors, warnings = inspect(clips, clip_zooms())
    for error in errors:
        print("❌", error)
    for warning in warnings:
        print("⚠️ ", warning)
    print(f"\nGATE CLIPES: {len(errors)} erro(s), {len(warnings)} aviso(s) em {len(clips)} trechos")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
