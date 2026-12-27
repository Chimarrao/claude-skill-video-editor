#!/usr/bin/env python3
"""Limpeza de ritmo da narração: encurta as pausas sem cortar fala, consoante nem respiração.

NÃO FAZ PARTE DA MONTAGEM. O usuário roda antes, edita o áudio à mão e só então entrega o pronto.wav para a edição. Nenhum outro
script daqui chama este, e ele só deve ser rodado quando o usuário pedir. É a mesma lógica do limpar_audio.py dele, com as mesmas opções.

  1. acha os silêncios de verdade (ffmpeg silencedetect);
  2. transcreve com o tempo de cada palavra (Groq; sem ele, faster-whisper neste computador);
  3. a pontuação por perto decide quanto de cada pausa fica: vírgula 0,20 s, ponto 0,28 s, ? ! … 0,36 s, sem pontuação 0,20 s;
  4. corta só o miolo do silêncio, mantendo as duas bordas;
  5. a primeira pausa longa, que separa a abertura do resto, fica inteira;
  6. num WAV, as amostras são copiadas direto: nada é recodificado nem muda de volume.

O original nunca é alterado. Sai pronto.wav na mesma pasta e, ao lado, <saida>_limpeza/ com o relatório, os cortes e as palavras.

Uso: clean_narration.py "<vídeo>/sem-título.wav" [--saida x.wav] [--forcar] [--palavras palavras.json] [--manter 54.09-56.53]
"""

import argparse
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "common")]
import groq_speech  # noqa: E402
import media  # noqa: E402
import speech_model  # noqa: E402

# Quanto fica de cada pausa, em segundos, conforme a pontuação por perto
KEEP = {"virgula": 0.20, "ponto": 0.28, "enfase": 0.36}
# Silêncio: nível, em dB, e duração mínima, em segundos
NOISE_DB, MIN_SILENCE = -35.0, 0.20
# Pausa a partir da qual a primeira é tratada como a quebra entre abertura e desenvolvimento
MIN_STRUCTURAL = 1.0
# Folga para ligar uma palavra a uma pausa, antes e depois dela, em segundos
BEFORE, AFTER = 0.25, 0.35
# Parte da pausa mantida logo depois da fala; o resto fica antes da próxima
FIRST_EDGE = 0.045
# Economia mínima para valer um corte, em segundos
MIN_GAIN = 0.005
# Pausas mostradas no relatório, em segundos
SHOWN_PAUSE = 0.6
# Formatos de WAV em que as amostras podem ser copiadas: PCM, ponto flutuante e estendido
RAW_FORMATS = (1, 3, 0xFFFE)


class CleaningError(Exception):
    """A limpeza não pode ser feita; nenhum arquivo foi gravado."""


def clock(seconds):
    """Tempo no formato 01:02.345.

    Args:
        seconds (float): Segundos.

    Returns:
        str: O tempo.
    """
    minutes, rest = divmod(max(seconds, 0.0), 60)
    return f"{int(minutes):02d}:{rest:06.3f}"


def file_hash(path):
    """SHA-256 de um arquivo.

    Args:
        path (Path): O arquivo.

    Returns:
        str: O hash.
    """
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def find_silences(path, noise_db=NOISE_DB, shortest=MIN_SILENCE):
    """Silêncios de um áudio.

    Args:
        path (Path): O áudio.
        noise_db (float): Nível abaixo do qual é silêncio.
        shortest (float): Duração mínima, em segundos.

    Returns:
        list: Pares (início, fim), em segundos.
    """
    command = ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", f"silencedetect=noise={noise_db}dB:d={shortest}", "-f", "null", "-"]
    result = subprocess.run(command, capture_output=True, text=True, errors="replace")
    if result.returncode:
        raise CleaningError(f"não deu para ler o áudio: {result.stderr[-400:]}")
    silences, start = [], None
    for line in result.stderr.splitlines():
        opened, closed = re.search(r"silence_start: (-?[0-9.]+)", line), re.search(r"silence_end: ([0-9.]+) \| silence_duration", line)
        if opened:
            start = max(0.0, float(opened.group(1)))
        if closed and start is not None:
            silences.append((start, float(closed.group(1))))
            start = None
    return silences


def measure_peak(path):
    """Pico do áudio.

    Args:
        path (Path): O áudio.

    Returns:
        float: Em dBFS.
    """
    command = ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"]
    found = re.search(r"max_volume: (-?[0-9.]+) dB", subprocess.run(command, capture_output=True, text=True, errors="replace").stderr)
    return float(found.group(1)) if found else float("-inf")


# ---------- transcrição ----------
def transcribe(audio, duration, language="pt", engine="auto"):
    """Palavras com o tempo de cada uma.

    Args:
        audio (Path): O áudio.
        duration (float): Duração dele, em segundos.
        language (str): Idioma da fala.
        engine (str): auto, groq ou local.

    Returns:
        tuple: Palavras (word, start e end) e o nome do motor usado.
    """
    if engine != "local":
        try:
            phrases = groq_speech.transcribe_file(audio, duration, language=language)
            return [word for phrase in phrases for word in phrase["words"]], f"groq {groq_speech.MODEL}"
        except groq_speech.SpeechUnavailable as error:
            if engine == "groq":
                raise CleaningError(f"transcrição: {error}") from error
            print(f"  Groq indisponível ({error}); usando este computador")
    try:
        from faster_whisper import WhisperModel
    except ImportError as error:
        raise CleaningError("faster-whisper não instalado: pip install faster-whisper") from error
    name = speech_model.pick_local_model(os.environ.get("WHISPER_MODEL"))
    segments, _ = WhisperModel(name, device="auto", compute_type="int8").transcribe(str(audio), language=language, word_timestamps=True, beam_size=5)
    return [{"word": word.word.strip(), "start": float(word.start), "end": float(word.end)} for segment in segments for word in segment.words or []], f"local {name}"


# ---------- decisão ----------
def nearby_punctuation(words, start, end):
    """Pontuação das palavras em volta de uma pausa.

    Args:
        words (list): Palavras com tempo.
        start (float): Começo da pausa.
        end (float): Fim dela.

    Returns:
        str: enfase, ponto, virgula, ou vazio.
    """
    kind = ""
    for word in words:
        if word["end"] < start - BEFORE or word["start"] > end + AFTER:
            continue
        text = word["word"].strip()
        if text.endswith(("?", "!", "…", "...")):
            kind = "enfase"
        elif text.endswith(".") and not kind:
            kind = "ponto"
        elif text.endswith(",") and not kind:
            kind = "virgula"
    return kind


def structural_pause(silences, duration, shortest=MIN_STRUCTURAL):
    """Primeira pausa longa que não está colada no começo nem no fim.

    Args:
        silences (list): Pares (início, fim).
        duration (float): Duração do áudio.
        shortest (float): Duração mínima.

    Returns:
        list: A pausa, ou lista vazia.
    """
    return next(([(start, end)] for start, end in silences if start > 0.05 and end < duration - 0.05 and end - start >= shortest), [])


def decide_cuts(silences, words, preserved, keep=None):
    """Quanto fica de cada pausa.

    Args:
        silences (list): Pares (início, fim).
        words (list): Palavras com tempo.
        preserved (list): Pausas que ficam inteiras.
        keep (Optional[dict]): Segundos mantidos por tipo; None usa KEEP.

    Returns:
        list: Dicionários com start, end, kept e kind.
    """
    keep, cuts = keep or KEEP, []
    for start, end in silences:
        length, middle = end - start, (start + end) / 2
        if any(first <= middle <= last for first, last in preserved):
            continue
        kind = nearby_punctuation(words, start, end) or "interna"
        kept = min(length, keep.get(kind, keep["virgula"]))
        if kept + MIN_GAIN < length:
            cuts.append({"start": round(start, 6), "end": round(end, 6), "kept": round(kept, 3), "kind": kind})
    return cuts


def kept_spans(cuts, duration):
    """Trechos do original que ficam.

    Args:
        cuts (list): Resultado de decide_cuts.
        duration (float): Duração do áudio.

    Returns:
        list: Pares (início, fim).
    """
    spans, cursor = [], 0.0
    for cut in cuts:
        if cut["start"] < cursor:
            continue
        first = min(FIRST_EDGE, cut["kept"] / 2)
        if cut["start"] + first > cursor:
            spans.append((cursor, cut["start"] + first))
        cursor = max(cursor, cut["end"] - max(0.0, cut["kept"] - first))
    if cursor < duration:
        spans.append((cursor, duration))
    return spans


# ---------- gravação sem perda ----------
def read_wav_header(path):
    """Onde estão as amostras de um WAV.

    Args:
        path (Path): O arquivo.

    Returns:
        Optional[dict]: format (bytes), rate, block, offset e size; None se não é um WAV que dá para copiar.
    """
    total, header = path.stat().st_size, None
    with open(path, "rb") as handle:
        start = handle.read(12)
        if len(start) < 12 or start[:4] != b"RIFF" or start[8:12] != b"WAVE":
            return None
        while len(chunk := handle.read(8)) == 8:
            name, size = chunk[:4], struct.unpack("<I", chunk[4:])[0]
            if name == b"fmt ":
                header = handle.read(size)
            elif name == b"data":
                if not header or len(header) < 16:
                    return None
                kind, _, rate = struct.unpack("<HHI", header[:8])
                block = struct.unpack("<H", header[12:14])[0]
                if kind not in RAW_FORMATS or not block:
                    return None
                return {"format": header, "rate": rate, "block": block, "offset": handle.tell(), "size": min(size, total - handle.tell())}
            else:
                handle.seek(size, 1)
            # Bloco de tamanho ímpar tem um byte de enchimento
            handle.seek(size % 2, 1)
    return None


def copy_samples(source, target, header, spans):
    """Grava um WAV só com os trechos escolhidos, copiando as amostras.

    Args:
        source (Path): O original.
        target (Path): Onde gravar.
        header (dict): Resultado de read_wav_header.
        spans (list): Pares (início, fim), em segundos.
    """
    rate, block, layout = header["rate"], header["block"], header["format"]
    frames, written = header["size"] // block, 0
    with open(source, "rb") as reader, open(target, "wb") as writer:
        writer.write(b"RIFF\0\0\0\0WAVEfmt " + struct.pack("<I", len(layout)) + layout + b"\0" * (len(layout) % 2) + b"data")
        size_position = writer.tell()
        writer.write(b"\0\0\0\0")
        for start, end in spans:
            first = min(max(round(start * rate), 0), frames)
            last = min(max(round(end * rate), first), frames)
            reader.seek(header["offset"] + first * block)
            remaining = (last - first) * block
            while remaining > 0 and (piece := reader.read(min(remaining, 1 << 20))):
                writer.write(piece)
                remaining -= len(piece)
                written += len(piece)
        writer.write(b"\0" * (written % 2))
        end_position = writer.tell()
        writer.seek(size_position)
        writer.write(struct.pack("<I", written))
        writer.seek(4)
        writer.write(struct.pack("<I", end_position - 8))


def render(source, target, spans):
    """Grava o áudio limpo; o que não é WAV é convertido antes, sem perda.

    Args:
        source (Path): O original.
        target (Path): Onde gravar.
        spans (list): Trechos que ficam.
    """
    partial = target.with_name(f".{target.stem}.part.wav")
    with tempfile.TemporaryDirectory() as folder:
        header = read_wav_header(source)
        if header is None:
            converted = Path(folder) / "fonte.wav"
            result = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-vn", "-c:a", "pcm_s24le", str(converted)], capture_output=True, text=True)
            header = read_wav_header(converted) if result.returncode == 0 else None
            if header is None:
                raise CleaningError(f"não deu para converter o áudio: {result.stderr[-300:]}")
            source = converted
        copy_samples(source, partial, header, spans)
    os.replace(partial, target)


# ---------- relatório ----------
def surroundings(words, start, end, count=5):
    """Palavras antes e depois de uma pausa.

    Args:
        words (list): Palavras com tempo.
        start (float): Começo da pausa.
        end (float): Fim dela.
        count (int): Palavras de cada lado.

    Returns:
        str: O texto, com ‖ no lugar da pausa.
    """
    before = [word["word"].strip() for word in words if word["end"] <= start + 0.05][-count:]
    after = [word["word"].strip() for word in words if word["start"] >= end - 0.05][:count]
    return f"…{' '.join(before)} ‖ {' '.join(after)}…"


def write_report(source, target, silences, words, cuts, preserved, engine):
    """Texto com o que foi feito e a lista das pausas longas.

    Args:
        source (Path): O original.
        target (Path): O áudio limpo.
        silences (list): Todas as pausas.
        words (list): Palavras com tempo.
        cuts (list): Pausas encurtadas.
        preserved (list): Pausas que ficaram inteiras.
        engine (str): Motor da transcrição.

    Returns:
        str: O relatório.
    """
    before, after = media.duration_of(source), media.duration_of(target)
    lines = [
        "LIMPEZA DE RITMO", f"Duração: {clock(before)} -> {clock(after)} (-{before - after:.2f}s)", f"Transcrição: {engine} ({len(words)} palavras)",
        f"Pausas encurtadas: {len(cuts)} de {len(silences)}", f"Pico: {measure_peak(source):.2f} dBFS -> {measure_peak(target):.2f} dBFS",
        "", f"Pausas de {SHOWN_PAUSE}s ou mais no original, para conferir qual ficou inteira:",
    ]
    for start, end in silences:
        if end - start >= SHOWN_PAUSE:
            mark = "  <- mantida" if any(first <= (start + end) / 2 <= last for first, last in preserved) else ""
            lines.append(f"  {clock(start)} -> {clock(end)}  {end - start:.2f}s  {surroundings(words, start, end)}{mark}")
    return "\n".join(lines) + "\n"


def parse_span(text):
    """Intervalo escrito na linha de comando.

    Args:
        text (str): INICIO-FIM, em segundos ou minutos:segundos.

    Returns:
        tuple: Início e fim, em segundos.
    """
    found = re.fullmatch(r"\s*([0-9.:]+)\s*-\s*([0-9.:]+)\s*", text)
    if not found:
        raise argparse.ArgumentTypeError("use INICIO-FIM em segundos, ex.: 54.09-56.53")
    values = []
    for side in found.groups():
        total = 0.0
        for number in side.split(":"):
            total = total * 60 + float(number)
        values.append(total)
    return tuple(values)


def clean(source, target, options):
    """Faz a limpeza completa.

    Args:
        source (Path): O original.
        target (Path): Onde gravar.
        options (argparse.Namespace): Opções da linha de comando.

    Returns:
        str: O relatório.
    """
    digest, duration = file_hash(source), media.duration_of(source)
    silences = find_silences(source, options.ruido_db, options.silencio_min)
    if options.sem_stt:
        words, engine = [], "desligada"
    elif options.palavras:
        words, engine = json.loads(options.palavras.read_text(encoding="utf8")), "reaproveitada"
    else:
        words, engine = transcribe(source, duration, options.idioma, options.motor)
    preserved = [] if options.sem_estrutural else options.manter or structural_pause(silences, duration, options.estrutural_min)
    cuts = decide_cuts(silences, words, preserved, {"virgula": options.virgula, "ponto": options.ponto, "enfase": options.enfase})
    spans = kept_spans(cuts, duration)
    render(source, target, spans)
    if file_hash(source) != digest:
        raise CleaningError("o original mudou durante a limpeza")
    notes = target.with_name(f"{target.stem}_limpeza")
    notes.mkdir(exist_ok=True)
    report = write_report(source, target, silences, words, cuts, preserved, engine)
    (notes / "relatorio.txt").write_text(report, encoding="utf8")
    (notes / "palavras.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf8")
    (notes / "cortes.json").write_text(json.dumps({"cuts": cuts, "kept": spans, "preserved": preserved}, ensure_ascii=False, indent=1), encoding="utf8")
    return report


def main(arguments=None):
    """Linha de comando.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        int: 1 se não deu para fazer.
    """
    parser = argparse.ArgumentParser(description="Limpeza de ritmo da narração (só quando o usuário pedir)")
    parser.add_argument("audio", type=Path)
    parser.add_argument("--saida", type=Path)
    parser.add_argument("--forcar", action="store_true", help="grava por cima se a saída já existe")
    parser.add_argument("--palavras", type=Path, help="reaproveita um arquivo de palavras, sem transcrever de novo")
    parser.add_argument("--manter", type=parse_span, action="append", default=[], help="pausa que fica inteira, INICIO-FIM")
    parser.add_argument("--sem-estrutural", action="store_true", help="não mantém nenhuma pausa longa")
    parser.add_argument("--estrutural-min", type=float, default=MIN_STRUCTURAL)
    parser.add_argument("--virgula", type=float, default=KEEP["virgula"])
    parser.add_argument("--ponto", type=float, default=KEEP["ponto"])
    parser.add_argument("--enfase", type=float, default=KEEP["enfase"])
    parser.add_argument("--ruido-db", type=float, default=NOISE_DB)
    parser.add_argument("--silencio-min", type=float, default=MIN_SILENCE)
    parser.add_argument("--idioma", default="pt")
    parser.add_argument("--motor", choices=["auto", "groq", "local"], default="auto")
    parser.add_argument("--sem-stt", action="store_true", help="não transcreve: toda pausa vale como vírgula")
    options = parser.parse_args(arguments)
    source = options.audio.expanduser().resolve()
    target = (options.saida.expanduser().resolve() if options.saida else source.with_name("pronto.wav"))
    try:
        if not source.is_file():
            raise CleaningError(f"áudio não encontrado: {source}")
        if source == target:
            raise CleaningError("a saída não pode ser o próprio original")
        if target.exists() and not options.forcar:
            raise CleaningError(f"{target.name} já existe: use --forcar ou --saida")
        print(clean(source, target, options))
    except CleaningError as error:
        print(f"!! {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
