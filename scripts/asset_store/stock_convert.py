"""Converte vídeos pesados de stock para H.264 na mesma resolução, para caberem no limite do Telegram. O original nunca é alterado.

O trabalho é feito em pedaços: se parar no meio, continua do ponto em que estava.
"""

import json
import math
import subprocess
import time
from fractions import Fraction
from pathlib import Path

from asset_store import stock_videos, store

# Conversões em andamento ou prontas, que ainda não entraram na biblioteca
FOLDER = f"{stock_videos.FOLDER}/.converted"
# Segundos de vídeo em cada pedaço
PART_SECONDS = 2
# Qualidade alta, sem perda visível. Um quadro inteiro por segundo e nenhum quadro B: o editor corta sem travar, e os pedaços se juntam sem emenda
VIDEO_OPTIONS = ("-c:v", "libx264", "-preset", "superfast", "-crf", "15", "-bf", "0", "-pix_fmt", "yuv420p")


class OutOfTime(Exception):
    """O tempo dado acabou; a conversão continua na próxima vez."""


def run_ffmpeg(*options):
    """Roda o ffmpeg.

    Args:
        *options (str): Opções da linha de comando.

    Raises:
        VideoError: Se ele falhar.
    """
    answer = subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, options)], capture_output=True, text=True)
    if answer.returncode:
        raise stock_videos.VideoError(f"o ffmpeg falhou: {answer.stderr.strip()[-300:]}")


def read_frames(path):
    """Conta os quadros de um vídeo.

    Args:
        path (Path): O arquivo.

    Returns:
        tuple: Quantidade de quadros (int) e quadros por segundo (Fraction).

    Raises:
        VideoError: Se o arquivo não disser quantos tem.
    """
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames,r_frame_rate", "-of", "json", str(path)]
    try:
        stream = json.loads(subprocess.run(command, capture_output=True, text=True).stdout)["streams"][0]
        return int(stream["nb_frames"]), Fraction(stream["r_frame_rate"])
    except (ValueError, KeyError, IndexError) as error:
        raise stock_videos.VideoError(f"{Path(path).name}: não deu para contar os quadros") from error


def convert_video(path, deadline=math.inf):
    """Converte um vídeo para H.264, na mesma resolução e com os mesmos quadros.

    Args:
        path (Path): O original.
        deadline (float): Hora de parar, em segundos do relógio.

    Returns:
        Path: O arquivo convertido.

    Raises:
        OutOfTime: Se o tempo acabar antes do fim.
        VideoError: Se o resultado não tiver os mesmos quadros.
    """
    path = Path(path)
    folder = store.ROOT / FOLDER
    target, parts = folder / f"{path.stem}.mp4", folder / f"{path.stem}.parts"
    if target.exists():
        return target
    parts.mkdir(parents=True, exist_ok=True)
    frames, rate = read_frames(path)
    step = round(rate * PART_SECONDS)
    names = []
    for start in range(0, frames, step):
        part = parts / f"{start:06}.mp4"
        names.append(part.name)
        if part.exists():
            continue
        if time.time() > deadline:
            raise OutOfTime(f"{path.name}: {start * 100 // frames}%")
        # meio quadro antes, para o arredondamento não pular o primeiro
        seek = max(0.0, float((start - 0.5) / rate))
        unfinished = part.with_suffix(".tmp.mp4")
        run_ffmpeg("-ss", f"{seek:.6f}", "-i", path, "-map", "0:v:0", "-frames:v", min(step, frames - start), *VIDEO_OPTIONS, "-g", round(rate), "-write_tmcd", 0, unfinished)
        unfinished.rename(part)
    order = parts / "order.txt"
    order.write_text("".join(f"file '{name}'\n" for name in names), encoding="utf8")
    joined = parts / "joined.mp4"
    run_ffmpeg("-f", "concat", "-i", order, "-i", path, "-map", "0:v:0", "-map", "1:a?", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-write_tmcd", 0, "-movflags", "+faststart", joined)
    if read_frames(joined)[0] != frames:
        raise stock_videos.VideoError(f"{path.name}: a conversão ficou com {read_frames(joined)[0]} de {frames} quadros")
    joined.rename(target)
    for leftover in parts.iterdir():
        leftover.unlink()
    parts.rmdir()
    return target


def convert_all(paths, seconds=math.inf):
    """Converte vários vídeos, pulando os que já estão na biblioteca e as cópias de um mesmo conteúdo.

    Args:
        paths (list): Os originais.
        seconds (float): Tempo máximo, em segundos.

    Returns:
        bool: True se terminou tudo.
    """
    deadline, notes = time.time() + seconds, store.ROOT / FOLDER / "originals.json"
    notes.parent.mkdir(parents=True, exist_ok=True)
    known = json.loads(notes.read_text(encoding="utf8")) if notes.exists() else {}
    seen = {}
    for number, path in enumerate(map(Path, paths), 1):
        label, key = f"[{number}/{len(paths)}] {path.name}:", f"{path}|{path.stat().st_size}"
        if key not in known:
            if time.time() > deadline:
                print("o tempo acabou: rode de novo para continuar")
                return False
            known[key] = store.file_hash(path, "sha256")
            notes.write_text(json.dumps(known, ensure_ascii=False, indent=1), encoding="utf8")
        digest = known[key]
        twin = seen.get(digest) or stock_videos.find_twin(digest)
        if twin:
            print(f"{label} mesmo conteúdo de {twin}, pulado", flush=True)
            continue
        seen[digest] = path.name
        try:
            target = convert_video(path, deadline)
        except OutOfTime as pause:
            print(f"o tempo acabou em {pause}: rode de novo para continuar")
            return False
        print(f"{label} {path.stat().st_size / 1e9:.2f} GB → {target.stat().st_size / 1e9:.2f} GB", flush=True)
    return True


def original_hash(path):
    """Hash de um original já lido por convert_all.

    Args:
        path (Path): O original.

    Returns:
        Optional[str]: O hash, ou None.
    """
    notes = store.ROOT / FOLDER / "originals.json"
    known = json.loads(notes.read_text(encoding="utf8")) if notes.exists() else {}
    return known.get(f"{path}|{Path(path).stat().st_size}")
