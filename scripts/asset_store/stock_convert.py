"""Converte vídeos pesados de stock para H.264 na mesma resolução, para caberem no limite do Telegram. O original nunca é alterado.

O trabalho é feito em pedaços: se parar no meio, continua do ponto em que estava.
"""

import hashlib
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


# Formatos que já servem como estão
READY_CODECS = ("h264", "hevc")
# Começo do nome dos formatos de cor com transparência
ALPHA_FORMATS = ("yuva", "argb", "rgba", "bgra", "abgr", "gbrap", "ya")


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


def has_alpha(path):
    """Diz se o vídeo tem fundo transparente, que o H.264 não guarda.

    Args:
        path (Path): O arquivo.

    Returns:
        bool: True se tiver.
    """
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=pix_fmt", "-of", "csv=p=0", str(path)]
    return subprocess.run(command, capture_output=True, text=True).stdout.strip().startswith(ALPHA_FORMATS)


def convert_video(path, deadline=math.inf):
    """Converte um vídeo para H.264, na mesma resolução e com os mesmos quadros.

    Args:
        path (Path): O original.
        deadline (float): Hora de parar, em segundos do relógio.

    Returns:
        Path: O arquivo convertido.

    Raises:
        OutOfTime: Se o tempo acabar antes do fim.
        VideoError: Se ele tiver transparência ou o resultado não tiver os mesmos quadros.
    """
    path = Path(path)
    folder = store.ROOT / FOLDER
    target, parts = folder / f"{path.stem}.mp4", folder / f"{path.stem}.parts"
    if target.exists():
        return target
    if has_alpha(path):
        raise stock_videos.VideoError(f"{path.name} tem fundo transparente, que o H.264 perde: inclua no formato original")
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


# ---------- importação de uma lista ----------
def pending_path():
    """Lista de vídeos já catalogados que esperam a conversão.

    Returns:
        Path: Arquivo JSON; não existe quando não há nada pendente.
    """
    return store.ROOT / stock_videos.FOLDER / ".imports" / "pending.json"


def read_pending():
    """Lê a lista pendente.

    Returns:
        list: Dados de cada vídeo: file, subject, keep (true = não converter) e os outros campos de stock_videos.EDITABLE.
    """
    lists = sorted(pending_path().parent.glob("*.json"), key=lambda path: (path != pending_path(), path.name))
    return [item for path in lists for item in json.loads(path.read_text(encoding="utf8"))]


def write_pending(items):
    """Grava a lista pendente num arquivo só, ou apaga se ela acabou.

    Args:
        items (list): O que ainda falta.
    """
    path = pending_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not items:
        for finished in path.parent.glob("*.json"):
            finished.unlink()
        return
    unfinished = path.with_suffix(".tmp")
    unfinished.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf8")
    unfinished.replace(path)
    for merged in set(path.parent.glob("*.json")) - {path}:
        merged.unlink()


def copy_with_hash(source, target):
    """Copia um arquivo e calcula o hash na mesma leitura, porque um HD externo é lento.

    Args:
        source (Path): O original.
        target (Path): A cópia.

    Returns:
        str: Hash sha256.
    """
    digest = hashlib.sha256()
    with source.open("rb") as origin, target.open("wb") as copy:
        while block := origin.read(store.BLOCK):
            digest.update(block)
            copy.write(block)
    return digest.hexdigest()


def import_item(item):
    """Inclui um vídeo da lista, convertendo antes se ele for pesado para editar e não tiver transparência.

    Args:
        item (dict): Dados dele.

    Returns:
        str: O que aconteceu.

    Raises:
        VideoError: Se o original não estiver acessível ou a conversão falhar.
    """
    details = dict(item)
    source, subject, keep = Path(details.pop("file")), details.pop("subject"), details.pop("keep", False)
    if not source.exists():
        raise stock_videos.VideoError("arquivo não encontrado: o HD está ligado?")
    folder = store.ROOT / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    copy = folder / f"original_{source.name}"
    try:
        digest = copy_with_hash(source, copy)
        twin = stock_videos.find_twin(digest)
        if twin:
            return f"repetido de {twin}, pulado"
        ready = keep or stock_videos.read_details(copy)["codec"] in READY_CODECS or has_alpha(copy)
        name = details.get("title") or source.stem
        if ready:
            return f"incluído no formato original como {stock_videos.add_video(copy, subject, name=name, **details)['name']}"
        converted = convert_video(copy)
        video = stock_videos.add_video(converted, subject, name=name, original_sha256=digest, **details)
        converted.unlink()
        return f"{source.stat().st_size / 1e9:.2f} GB → {video['bytes'] / 1e9:.2f} GB, incluído como {video['name']}"
    finally:
        copy.unlink(missing_ok=True)


def import_pending():
    """Converte e inclui tudo o que está na lista pendente. O que falhar continua nela.

    Returns:
        int: 0 se deu tudo certo, 1 se algo falhou.
    """
    items = read_pending()
    write_pending(items)
    failed = []
    for number, item in enumerate(items, 1):
        label = f"[{number}/{len(items)}] {Path(item['file']).name}:"
        print(f"{label} {item.get('title') or 'convertendo'}…", flush=True)
        try:
            print(f"{label} {import_item(item)}", flush=True)
        except (stock_videos.VideoError, OSError, subprocess.CalledProcessError) as error:
            failed.append(item)
            print(f"{label} !! {error}", flush=True)
        write_pending(failed + items[number:])
    print(f"prontos: {len(items) - len(failed)} de {len(items)}")
    return 1 if failed else 0
