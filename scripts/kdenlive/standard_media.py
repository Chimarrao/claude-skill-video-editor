"""Mídia padronizada: uma cópia de tudo que o projeto usa, já na taxa de quadros dele.

Editor que recebe 30 quadros numa linha do tempo de 60 precisa converter na hora, e cada um faz isso do seu jeito. Aqui a
conversão já vem pronta: de 30 para 60 cada quadro aparece duas vezes; de 60 para 30 sai um sim, um não. O som vira WAV
estéreo de 48 kHz, para nenhum editor mudar o volume de som mono.

O nome leva a taxa (`clipe_60.mp4`): ao procurar mídia, o editor não confunde a versão de uma pasta com a da outra.
"""

import json
import os
import shutil
import subprocess
import tempfile
from fractions import Fraction
from math import ceil
from pathlib import Path

# Qualidade do H.264 recodificado (menor é melhor; abaixo de 14 não se vê diferença) e quadros-chave por segundo
QUALITY, KEYFRAMES_PER_SECOND = 12, 1
# Formato do som e extensões tratadas como foto
AUDIO_FORMAT = ["-ar", "48000", "-ac", "2", "-c:a", "pcm_s24le"]
IMAGES = (".png", ".jpg", ".jpeg", ".webp")  # copiadas como estão
# Codecs em que todo quadro é inteiro: dá para repetir sem recodificar
WHOLE_FRAME_CODECS = ("prores",)
# Duração de cada pedaço ao recodificar um vídeo comprido, em segundos
PIECE_SECONDS = 60


class MediaError(Exception):
    """Um arquivo padronizado não saiu como devia."""


def describe(path):
    """Taxa, quadros e codec de um arquivo.

    Args:
        path (Path): Arquivo de mídia.

    Returns:
        Optional[dict]: rate (Fraction), frames (int), codec, average (Fraction) e colors (dict); None se não há vídeo.
    """
    fields = "codec_name,r_frame_rate,avg_frame_rate,nb_frames,duration,color_primaries,color_transfer,color_space"
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", f"stream={fields}", "-of", "json", str(path)]
    streams = json.loads(subprocess.run(command, capture_output=True, text=True, check=True).stdout)["streams"]
    if not streams or streams[0]["r_frame_rate"] == "0/0":
        return None
    stream = streams[0]
    rate = Fraction(stream["r_frame_rate"])
    frames = int(stream.get("nb_frames") or round(Fraction(stream["duration"]) * rate))
    colors = {name: stream[name] for name in ("color_primaries", "color_transfer", "color_space") if stream.get(name, "unknown") != "unknown"}
    return {"rate": rate, "average": Fraction(stream["avg_frame_rate"]), "frames": frames, "codec": stream["codec_name"], "colors": colors}


def run(*arguments):
    """Roda o FFmpeg sem disputar o processador com quem está usando o computador.

    Args:
        arguments (tuple): Argumentos do FFmpeg.
    """
    done = subprocess.run(["nice", "-n", "15", "ffmpeg", "-v", "error", "-y", *map(str, arguments)], capture_output=True, text=True)
    if done.returncode:
        raise MediaError(done.stderr.strip()[-300:])


def repeat_frames(source, target, info, fps):
    """Repete cada quadro sem recodificar: a imagem fica idêntica, com transparência e tudo.

    Args:
        source (Path): Arquivo original.
        target (Path): Arquivo de saída.
        info (dict): Retorno de describe.
        fps (int): Taxa nova, múltipla da original.
    """
    times, total = int(fps / info["rate"]), int(info["frames"] * fps / info["rate"])
    # No disco temporário: o arquivo é aberto uma vez por quadro, e numa pasta montada isso leva dez vezes mais
    with tempfile.TemporaryDirectory() as folder:
        shutil.copyfile(source, Path(folder, "origem.mov"))
        lines = ["ffconcat version 1.0"]
        # Um quadro a mais no fim, cortado na segunda passada: sem isso o último sairia com o dobro da duração
        for index in [*range(info["frames"]), info["frames"] - 1]:
            first, last = float(index / info["rate"]), float((index + Fraction(1, 2)) / info["rate"])
            lines += [f"file origem.mov\ninpoint {first:.6f}\noutpoint {last:.6f}"] * times
        listing, joined = Path(folder, "lista.txt"), target.with_name(f".junto_{target.name}")
        listing.write_text("\n".join(lines), encoding="utf8")
        run("-f", "concat", "-safe", 0, "-i", listing, "-map", "0:v:0", "-c", "copy", "-bsf:v", "setts=ts=N*1000", "-video_track_timescale", fps * 1000, joined)
        run("-i", joined, "-c", "copy", "-frames:v", total, "-video_track_timescale", fps * 1000, target)
    joined.unlink()


def recode(source, target, info, fps):
    """Recodifica na taxa nova, sem perda visível.

    Args:
        source (Path): Arquivo original.
        target (Path): Arquivo de saída.
        info (dict): Retorno de describe.
        fps (int): Taxa nova.
    """
    names = {"color_primaries": "-color_primaries", "color_transfer": "-color_trc", "color_space": "-colorspace"}
    colors = [text for name, value in info["colors"].items() for text in (names[name], value)]
    if target.suffix == ".mov":
        codec = ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-vendor", "apl0"]
    else:
        codec = ["-c:v", "libx264", "-preset", "veryfast", "-crf", QUALITY, "-pix_fmt", "yuv420p", "-g", max(1, fps // KEYFRAMES_PER_SECOND), "-movflags", "+faststart"]
    options = ["-map", "0:v:0", "-an", "-vf", f"fps={fps}", *codec, *colors, "-video_track_timescale", fps * 1000]
    length = info["frames"] / info["rate"]
    if length <= 2 * PIECE_SECONDS:
        run("-i", source, *options, target)
        return
    # Vídeo comprido vai em pedaços guardados em disco: interrompido, continua do pedaço em que parou
    folder = target.with_name(f".pedacos_{target.stem}")
    folder.mkdir(exist_ok=True)
    pieces = [folder / f"{number:03d}{target.suffix}" for number in range(ceil(length / PIECE_SECONDS))]
    for number, piece in enumerate(pieces):
        if not piece.exists():
            unfinished = piece.with_name(f"parcial_{piece.name}")
            run("-ss", number * PIECE_SECONDS, "-t", PIECE_SECONDS, "-i", source, *options, unfinished)
            os.replace(unfinished, piece)
    listing = folder / "lista.txt"
    listing.write_text("".join(f"file {piece.name}\n" for piece in pieces), encoding="utf8")
    run("-f", "concat", "-i", listing, "-c", "copy", "-video_track_timescale", fps * 1000, target)
    shutil.rmtree(folder)


def standard_name(path, fps):
    """Nome do arquivo padronizado.

    Args:
        path (Path): Arquivo original.
        fps (int): Quadros por segundo.

    Returns:
        str: O nome.
    """
    path = Path(path)
    if path.suffix.lower() in IMAGES:
        return f"{path.stem}_{fps}{path.suffix}"
    if path.suffix.lower() in (".wav", ".mp3", ".m4a", ".aac", ".flac"):
        return f"{path.stem}_{fps}.wav"
    return f"{path.stem}_{fps}{'.mov' if path.suffix.lower() == '.mov' else '.mp4'}"


def convert(source, target, fps):
    """Gera um arquivo padronizado e confere taxa e número de quadros.

    Args:
        source (Path): Arquivo original.
        target (Path): Arquivo de saída.
        fps (int): Quadros por segundo.
    """
    # Só ganha o nome definitivo depois de conferido: interrompido no meio, é refeito na próxima vez
    draft = target.with_name(f".parcial_{target.name}")
    info = None if source.suffix.lower() in IMAGES else describe(source)
    if source.suffix.lower() in IMAGES:
        shutil.copyfile(source, draft)
    elif info is None:
        # Mono vai inteiro para os dois lados; o FFmpeg, sozinho, abaixaria 3 dB
        probe = ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels", "-of", "csv=p=0", str(source)]
        mono = subprocess.run(probe, capture_output=True, text=True, check=True).stdout.strip().startswith("1")
        run("-i", source, "-map", "0:a:0", *(["-af", "pan=stereo|c0=c0|c1=c0"] if mono else []), *AUDIO_FORMAT, draft)
    elif info["rate"] == info["average"] == fps and source.suffix == target.suffix:
        run("-i", source, "-map", "0:v:0", "-c", "copy", draft)
    elif info["codec"] in WHOLE_FRAME_CODECS and target.suffix == ".mov" and (fps / info["rate"]).denominator == 1:
        repeat_frames(source, draft, info, fps)
    else:
        recode(source, draft, info, fps)
    if info:
        made, expected = describe(draft), info["frames"] * fps / info["rate"]
        if made["rate"] != fps or made["average"] != fps or abs(made["frames"] - expected) > 2:
            raise MediaError(f"{target.name}: saiu com {float(made['average']):.3f} quadros por segundo e {made['frames']} quadros (esperado {fps} e {float(expected):.0f})")
    os.replace(draft, target)


def standardize(timeline, folder, fps):
    """Padroniza a mídia de uma linha do tempo e aponta os clipes para ela. Retomável: arquivo pronto não é refeito.

    Args:
        timeline (Timeline): Linha do tempo; é alterada.
        folder (Path): Pasta desta taxa.
        fps (int): Quadros por segundo.

    Returns:
        int: Quantos arquivos o projeto usa.
    """
    folder.mkdir(parents=True, exist_ok=True)
    targets = {}
    for clip in (clip for track in timeline.tracks for clip in track.clips):
        source = Path(clip.path)
        if source not in targets:
            target, number = folder / standard_name(source, fps), 2
            while target in targets.values():
                # Dois arquivos diferentes com o mesmo nome
                target, number = folder / standard_name(source.with_name(f"{source.stem} {number}{source.suffix}"), fps), number + 1
            targets[source] = target
            if source.exists() and not (target.exists() and target.stat().st_mtime >= source.stat().st_mtime):
                convert(source, target, fps)
                print(f"  {target.name}", flush=True)
        clip.path = str(targets[source])
    return len(targets)
