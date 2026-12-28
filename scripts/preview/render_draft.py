#!/usr/bin/env python3
"""Prévia rápida: transforma um rascunho do CapCut num MP4 leve, sem abrir o CapCut.

Serve para conferir o vídeo inteiro antes de abrir o projeto, inclusive depois de editado. É só para olhar: o vídeo final sai do CapCut.

Uso: render_draft.py <pasta do rascunho> [saida.mp4] [--height 540] [--from S] [--to S] [--budget S] [--no-captions]
  saída padrão: previa.mp4 na pasta de trabalho (--work), que fica em <temporária>/previa_<rascunho>
Saída: 0 = pronto · 1 = erro · 2 = acabou o tempo; rodar de novo continua de onde parou

O vídeo é feito em pedaços, um por corte. Pedaço que não mudou é reaproveitado, então refazer a prévia depois de um ajuste leva segundos.
Não aparecem: efeitos, filtros e transições do próprio CapCut, e a animação das legendas.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import astuple
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / folder) for folder in ("kdenlive", "common")]
import draft_reader  # noqa: E402
import media  # noqa: E402
from draft_reader import MICROSECONDS  # noqa: E402

# Altura padrão da prévia, em pixels (num vídeo em pé, é o lado menor)
DEFAULT_HEIGHT = 540
# Duração máxima de um pedaço, em segundos: pedaço curto perde pouco trabalho se a chamada for interrompida
MAX_SLICE = 12
# Pedaços feitos ao mesmo tempo
WORKERS = 4
# Tempo reservado, em segundos, para terminar os pedaços já começados
SLICE_RESERVE = 25
# Som da prévia: amostras por segundo e canais
RATE, CHANNELS = 32000, 2
# Volume tratado como mudo
SILENT = 0.001
# Arquivos com transparência não tampam o que está embaixo
ALPHA_SUFFIXES = (".mov", ".mkv", ".png", ".webp", ".gif")
# Tamanho 7 do CapCut num quadro de 1080 linhas vira letra de uns 53 px (estimativa)
CAPTION_FACTOR = 7.6 / 1080
# Pacote de marca da skill
BRAND_PACK = Path(__file__).resolve().parents[2] / "private" / "brand_pack"
# Vezes que um vídeo com transparência pode aparecer sem ganhar uma cópia pequena
MAX_REPEATS = 3
# Muda quando o jeito de desenhar muda, para não reaproveitar pedaço antigo
CACHE_VERSION = "1"


class Sizes:
    """Tamanho de cada arquivo de imagem ou vídeo, medido uma vez só."""

    def __init__(self):
        """Começa vazio."""
        self.known = {}

    def of(self, path):
        """Largura e altura de um arquivo.

        Args:
            path (str): O arquivo.

        Returns:
            tuple: Largura e altura, em pixels.
        """
        if path not in self.known:
            width, height = media.probe(path, "stream=width,height", "-select_streams", "v:0").split("\n")[0].split(",")[:2]
            self.known[path] = int(width), int(height)
        return self.known[path]


def placed_size(size, canvas, scale):
    """Tamanho do clipe na tela: no CapCut, escala 1 é o vídeo inteiro contido no quadro.

    Args:
        size (tuple): Largura e altura do arquivo.
        canvas (tuple): Largura e altura da prévia.
        scale (float): Escala do clipe.

    Returns:
        tuple: Largura e altura, em pixels.
    """
    fit = min(canvas[0] / size[0], canvas[1] / size[1])
    return size[0] * fit * scale, size[1] * fit * scale


def covers_screen(clip, sizes, canvas):
    """True se o clipe tampa tudo que está embaixo dele.

    Args:
        clip (Clip): O clipe.
        sizes (Sizes): Tamanhos dos arquivos.
        canvas (tuple): Largura e altura da prévia.

    Returns:
        bool: True se tampa.
    """
    if Path(clip.path).suffix.lower() in ALPHA_SUFFIXES or clip.opacity < 1 or clip.offset_x or clip.offset_y:
        return False
    width, height = placed_size(sizes.of(clip.path), canvas, min([clip.scale, *(scale for _, scale in clip.zoom)]))
    return width >= canvas[0] - 2 and height >= canvas[1] - 2


def cut_points(clips, first, last, fps):
    """Divide o tempo nos instantes em que algum clipe entra ou sai.

    Args:
        clips (list): Clipes de vídeo.
        first (int): Primeiro quadro.
        last (int): Quadro final, fora.
        fps (float): Quadros por segundo.

    Returns:
        list: Pares (quadro inicial, quadro final).
    """
    edges = {first, last}
    for clip in clips:
        edges |= {round(moment * fps / MICROSECONDS) for moment in (clip.start, clip.start + clip.duration)}
    edges = sorted(edge for edge in edges if first <= edge <= last)
    longest = int(MAX_SLICE * fps)
    return [(start, min(start + longest, end)) for begin, end in zip(edges, edges[1:]) for start in range(begin, end, longest)]


def visible_clips(tracks, middle, sizes, canvas):
    """Clipes que aparecem num instante, de baixo para cima, sem os que estão tampados.

    Args:
        tracks (list): Trilhas de vídeo.
        middle (int): Instante, em microssegundos.
        sizes (Sizes): Tamanhos dos arquivos.
        canvas (tuple): Largura e altura da prévia.

    Returns:
        list: Os clipes.
    """
    visible = []
    for track in tracks:
        for clip in track.clips:
            if clip.start <= middle < clip.start + clip.duration and clip.opacity > 0:
                if covers_screen(clip, sizes, canvas):
                    visible = []
                visible.append(clip)
    return visible


def zoom_expression(clip, offset):
    """Escala do clipe ao longo do pedaço, na linguagem do ffmpeg.

    Args:
        clip (Clip): O clipe, com keyframes de escala.
        offset (float): Começo do pedaço dentro do clipe, em segundos.

    Returns:
        str: A expressão, em função de t.
    """
    points = [(moment / MICROSECONDS - offset, scale) for moment, scale in clip.zoom]
    expression = f"{points[-1][1]:.5f}"
    for (start, before), (end, after) in reversed(list(zip(points, points[1:]))):
        slope = (after - before) / max(end - start, 1e-6)
        expression = f"if(lt(t,{end:.4f}),{before:.5f}+({slope:.7f})*(t-({start:.4f})),{expression})"
    return f"if(lt(t,{points[0][0]:.4f}),{points[0][1]:.5f},{expression})"


def ass_time(seconds):
    """Instante no formato do .ass: 0:00:01.23.

    Args:
        seconds (float): Segundos.

    Returns:
        str: O instante.
    """
    hundredths = max(0, round(seconds * 100))
    return f"{hundredths // 360000}:{hundredths // 6000 % 60:02d}:{hundredths // 100 % 60:02d}.{hundredths % 100:02d}"


def ass_document(captions, start, canvas):
    """Legendas de um pedaço. Cada uma sai com o tamanho, a cor e a altura que tem no CapCut.

    Args:
        captions (list): Legendas visíveis no pedaço.
        start (float): Começo do pedaço, em segundos.
        canvas (tuple): Largura e altura da prévia.

    Returns:
        str: O arquivo .ass.
    """
    width, height = canvas
    lines = [
        "[Script Info]", f"PlayResX: {width}", f"PlayResY: {height}", "WrapStyle: 0", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, Bold, BorderStyle, Outline, Alignment, MarginL, MarginR",
        f"Style: S,Inter,20,&H00FFFFFF,&H00000000,1,1,{height * 0.003:.1f},5,{width // 20},{width // 20}",
        "[Events]", "Format: Layer, Start, End, Style, Text",
    ]
    for caption in captions:
        size = caption.style.get("size", 7) * CAPTION_FACTOR * height * (min(width, height) / height)
        color = caption.style.get("color", "#FFFFFF").lstrip("#")
        y = height / 2 * (1 - caption.style.get("offset_y", -0.73))
        # O libass escreve a cor ao contrário: azul, verde, vermelho
        look = rf"{{\pos({width / 2:.0f},{y:.0f})\fs{size:.0f}\c&H{color[4:6]}{color[2:4]}{color[0:2]}&}}"
        begin = caption.start / MICROSECONDS - start
        text = caption.text.replace("\n", r"\N").replace("{", "(").replace("}", ")")
        lines.append(f"Dialogue: 0,{ass_time(begin)},{ass_time(begin + caption.duration / MICROSECONDS)},S,{look}{text}")
    return "\n".join(lines) + "\n"


def drawing(clips, captions_file, span, fps, canvas, sizes, fast=True):
    """Entradas e filtros do ffmpeg que desenham um pedaço.

    Args:
        clips (list): Clipes visíveis, de baixo para cima.
        captions_file (Optional[Path]): Legendas do pedaço.
        span (tuple): Quadro inicial e final.
        fps (float): Quadros por segundo.
        canvas (tuple): Largura e altura da prévia.
        sizes (Sizes): Tamanhos dos arquivos.
        fast (bool): Decodifica com menos qualidade, para a prévia.

    Returns:
        tuple: Entradas e filtros; a imagem sai em [out].
    """
    width, height = canvas
    start, length = span[0] / fps, (span[1] - span[0]) / fps
    inputs = ["-f", "lavfi", "-i", f"color=black:s={width}x{height}:r={fps:g}:d={length:.4f}"]
    graph, below = [], "[0:v]"
    for index, clip in enumerate(clips, start=1):
        offset = start - clip.start / MICROSECONDS
        if clip.is_image:
            inputs += ["-loop", "1", "-framerate", f"{fps:g}", "-t", f"{length:.4f}", "-i", clip.path]
        else:
            source = max(0, clip.source_start / MICROSECONDS + offset * clip.speed)
            inputs += [*(["-skip_loop_filter", "all"] if fast else []), "-ss", f"{source:.4f}", "-t", f"{length * clip.speed + 0.1:.4f}", "-i", clip.path]
        clip_width, clip_height = placed_size(sizes.of(clip.path), canvas, 1 if clip.zoom else clip.scale)
        steps = [f"[{index}:v]setpts=(PTS-STARTPTS)/{clip.speed:g}", f"fps={fps:g}"]
        if clip.zoom:
            zoom = zoom_expression(clip, offset)
            steps.append(f"scale=w='2*round({clip_width / 2:.3f}*({zoom}))':h='2*round({clip_height / 2:.3f}*({zoom}))':eval=frame")
        else:
            steps.append(f"scale={2 * round(clip_width / 2)}:{2 * round(clip_height / 2)}")
        if clip.opacity < 1:
            steps.append(f"format=yuva420p,colorchannelmixer=aa={clip.opacity:.3f}")
        graph.append(",".join(steps) + f"[c{index}]")
        left, top = f"(W-w)/2+{clip.offset_x * width / 2:.2f}", f"(H-h)/2-({clip.offset_y * height / 2:.2f})"
        graph.append(f"{below}[c{index}]overlay=x='{left}':y='{top}':eof_action=repeat[v{index}]")
        below = f"[v{index}]"
    if captions_file:
        graph.append(f"{below}ass={captions_file.name}[out]")
    else:
        graph.append(f"{below}null[out]")
    return inputs, ";".join(graph)


def slice_command(clips, captions_file, span, fps, canvas, sizes, output):
    """Comando do ffmpeg que grava um pedaço da prévia.

    Args:
        clips (list): Clipes visíveis, de baixo para cima.
        captions_file (Optional[Path]): Legendas do pedaço.
        span (tuple): Quadro inicial e final.
        fps (float): Quadros por segundo.
        canvas (tuple): Largura e altura da prévia.
        sizes (Sizes): Tamanhos dos arquivos.
        output (Path): Onde gravar.

    Returns:
        list: O comando.
    """
    inputs, graph = drawing(clips, captions_file, span, fps, canvas, sizes)
    return [
        "ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[out]", "-frames:v", str(span[1] - span[0]),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p", "-threads", "1", "-video_track_timescale", "30000", str(output),
    ]


class StillMaker:
    """Tira quadros parados de um rascunho, no tamanho do projeto."""

    def __init__(self, draft_dir, left_out=()):
        """Lê o rascunho.

        Args:
            draft_dir (Path): Pasta do rascunho.
            left_out (tuple): Trilhas que não aparecem.
        """
        timeline = draft_reader.read_draft(draft_dir)
        settle_media(timeline, [BRAND_PACK])
        self.fps, self.canvas, self.sizes = timeline.fps, (timeline.width, timeline.height), Sizes()
        self.tracks = [track for track in timeline.tracks if track.kind == "video" and track.name not in left_out]

    def save(self, frame, output):
        """Grava um quadro em PNG, sem legenda.

        Args:
            frame (int): Número do quadro.
            output (Path): Onde gravar.
        """
        middle = round((frame + 0.5) * MICROSECONDS / self.fps)
        clips = visible_clips(self.tracks, middle, self.sizes, self.canvas)
        inputs, graph = drawing(clips, None, (frame, frame + 1), self.fps, self.canvas, self.sizes, fast=False)
        # Matriz declarada e conta sem arredondar para baixo: quem gravar de volta do mesmo jeito recupera a cor exata. Sem perfil no PNG, senão o Chrome "corrige" a cor
        convert = "scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=bicubic+accurate_rnd+full_chroma_int+full_chroma_inp,format=rgb24,setparams=color_primaries=unknown:color_trc=unknown"
        command = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", f"{graph};[out]{convert}[png]", "-map", "[png]", "-frames:v", "1", str(output)]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0:
            raise draft_reader.DraftError(f"quadro {frame}: {result.stderr.strip()[-400:]}")


def file_stamp(path):
    """Identifica o conteúdo de um arquivo sem ler o arquivo todo.

    Args:
        path (str): O arquivo.

    Returns:
        str: Tamanho e data de gravação.
    """
    status = os.stat(path)
    return f"{path}:{status.st_size}:{status.st_mtime_ns}"


def render_slice(span, tracks, captions, fps, canvas, sizes, work):
    """Desenha um pedaço, ou aproveita o que já está pronto.

    Args:
        span (tuple): Quadro inicial e final.
        tracks (list): Trilhas de vídeo.
        captions (list): Todas as legendas.
        fps (float): Quadros por segundo.
        canvas (tuple): Largura e altura da prévia.
        sizes (Sizes): Tamanhos dos arquivos.
        work (Path): Pasta de trabalho.

    Returns:
        Path: O arquivo do pedaço.
    """
    begin, end = (round(frame * MICROSECONDS / fps) for frame in span)
    clips = visible_clips(tracks, (begin + end) // 2, sizes, canvas)
    texts = [caption for caption in captions if caption.start < end and caption.start + caption.duration > begin]
    document = ass_document(texts, begin / MICROSECONDS, canvas) if texts else ""
    # O instante do clipe entra relativo ao pedaço: mudar algo antes dele não obriga a refazer
    pieces = [(clip.start - begin, *astuple(clip)[2:], file_stamp(clip.path)) for clip in clips]
    digest = hashlib.sha1(json.dumps([CACHE_VERSION, span[1] - span[0], fps, canvas, pieces, document]).encode()).hexdigest()[:20]
    output = work / f"{digest}.mp4"
    if output.exists():
        return output
    captions_file = None
    if document:
        captions_file = work / f"{digest}.ass"
        captions_file.write_text(document, encoding="utf8")
    partial = work / f"{digest}.part.mp4"
    result = subprocess.run(slice_command(clips, captions_file, span, fps, canvas, sizes, partial), cwd=work, capture_output=True, text=True)
    if result.returncode != 0:
        raise draft_reader.DraftError(f"pedaço em {begin / MICROSECONDS:.1f}s: {result.stderr.strip()[-400:]}")
    os.replace(partial, output)
    if captions_file:
        captions_file.unlink()
    return output


def decode_audio(clip):
    """Som de um clipe, já na velocidade certa.

    Args:
        clip (Clip): O clipe.

    Returns:
        ndarray: Amostras por canal; vazio se o arquivo não tem som.
    """
    length = clip.duration / MICROSECONDS
    speed = []
    remaining = clip.speed
    # O atempo do ffmpeg vai de 0,5 a 2 com boa qualidade; acima disso, vários em sequência
    while remaining > 2 or remaining < 0.5:
        step = 2 if remaining > 2 else 0.5
        speed.append(f"atempo={step}")
        remaining /= step
    if abs(remaining - 1) > 1e-6:
        speed.append(f"atempo={remaining:.5f}")
    command = ["ffmpeg", "-v", "error", "-ss", f"{clip.source_start / MICROSECONDS:.4f}", "-t", f"{length * clip.speed:.4f}", "-i", clip.path, "-vn"]
    command += (["-af", ",".join(speed)] if speed else []) + ["-ac", str(CHANNELS), "-ar", str(RATE), "-f", "f32le", "-"]
    raw = subprocess.run(command, capture_output=True).stdout
    return np.frombuffer(raw[: len(raw) // (4 * CHANNELS) * 4 * CHANNELS], np.float32).reshape(-1, CHANNELS)


def mix_audio(timeline, first, last):
    """Mistura todas as trilhas de som, com volumes e fades.

    Args:
        timeline (Timeline): Linha do tempo do rascunho.
        first (float): Começo, em segundos.
        last (float): Fim, em segundos.

    Returns:
        ndarray: Amostras por canal.
    """
    total = np.zeros((round((last - first) * RATE), CHANNELS), np.float32)
    decoded = {}
    for track in timeline.tracks:
        for clip in track.clips:
            start, end = clip.start / MICROSECONDS, (clip.start + clip.duration) / MICROSECONDS
            if clip.volume <= SILENT or clip.is_image or end <= first or start >= last:
                continue
            key = clip.path, clip.source_start, clip.duration, clip.speed
            # Efeito curto se repete dezenas de vezes; trilha longa não vale guardar
            sound = decoded.get(key)
            if sound is None:
                sound = decode_audio(clip)
                if clip.duration < 5 * MICROSECONDS:
                    decoded[key] = sound
            sound = sound * clip.volume
            for length, reverse in ((clip.fade_in, 1), (clip.fade_out, -1)):
                samples = min(len(sound), round(length / MICROSECONDS * RATE))
                if samples:
                    sound[::reverse][:samples] *= np.linspace(0, 1, samples, dtype=np.float32)[:, None]
            position = round((start - first) * RATE)
            skipped = max(0, -position)
            piece = sound[skipped : skipped + len(total) - max(0, position)]
            total[max(0, position) : max(0, position) + len(piece)] += piece
    return np.clip(total, -1, 1)


def write_preview(slices, sound, work, output):
    """Junta os pedaços e o som.

    Args:
        slices (list): Arquivos dos pedaços, em ordem.
        sound (ndarray): O som misturado.
        work (Path): Pasta de trabalho.
        output (Path): Onde gravar.
    """
    listing = work / "pedacos.txt"
    listing.write_text("".join(f"file '{path.name}'\n" for path in slices), encoding="utf8")
    partial = output.with_name(f".{output.stem}.part.mp4")
    command = [
        "ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-f", "f32le", "-ar", str(RATE), "-ac", str(CHANNELS), "-i", "-",
        "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(partial),
    ]
    result = subprocess.run(command, input=sound.tobytes(), capture_output=True)
    if result.returncode != 0:
        raise draft_reader.DraftError(f"junção da prévia: {result.stderr.decode(errors='replace')[-400:]}")
    os.replace(partial, output)


def settle_media(timeline, folders):
    """Resolve a mídia que não está no caminho gravado: procura pelo nome em outras pastas e tira da prévia o que não achar.

    A música e a vinheta que o CapCut guarda nas predefinições dele existem também no pacote de marca, com o mesmo nome.

    Args:
        timeline (Timeline): Linha do tempo do rascunho; é alterada.
        folders (list): Pastas onde procurar.

    Returns:
        list: Arquivos que ficaram de fora.
    """
    replacements = {}
    for path in draft_reader.missing_files(timeline):
        found = (match for folder in folders if folder.is_dir() for match in folder.rglob(Path(path).name))
        replacements[path] = str(next(found, "")) or None
    for track in timeline.tracks:
        for clip in track.clips:
            clip.path = replacements.get(clip.path, clip.path)
        track.clips = [clip for clip in track.clips if clip.path]
    return sorted(path for path, replacement in replacements.items() if not replacement)


def shrink_repeated(tracks, canvas, work):
    """Troca por uma cópia pequena o vídeo com transparência que se repete (o avatar): abrir o original dezenas de vezes é o que mais demora.

    Args:
        tracks (list): Trilhas de vídeo; os clipes são alterados.
        canvas (tuple): Largura e altura da prévia.
        work (Path): Pasta de trabalho.
    """
    clips = [clip for track in tracks for clip in track.clips if Path(clip.path).suffix.lower() == ".mov"]
    counts = Counter(clip.path for clip in clips)
    for path in [path for path, count in counts.items() if count > MAX_REPEATS]:
        copy = work / f"leve_{hashlib.sha1(f'{file_stamp(path)}{canvas}'.encode()).hexdigest()[:16]}.mkv"
        if not copy.exists():
            partial = copy.with_suffix(".part.mkv")
            command = ["ffmpeg", "-v", "error", "-y", "-i", path, "-an", "-vf", f"scale={canvas[0]}:-2,format=yuva420p", "-c:v", "ffv1", "-g", "1", str(partial)]
            subprocess.run(command, check=True)
            os.replace(partial, copy)
        for clip in clips:
            if clip.path == path:
                clip.path = str(copy)


def preview_canvas(timeline, height):
    """Tamanho da prévia, na proporção do projeto.

    Args:
        timeline (Timeline): Linha do tempo do rascunho.
        height (int): Lado menor pedido, em pixels.

    Returns:
        tuple: Largura e altura, pares.
    """
    factor = height / min(timeline.width, timeline.height)
    return tuple(2 * round(side * factor / 2) for side in (timeline.width, timeline.height))


def render(draft_dir, output, work, height=DEFAULT_HEIGHT, first=0.0, last=None, budget=float("inf"), captions=True, media_folders=(BRAND_PACK,)):
    """Faz a prévia de um rascunho.

    Args:
        draft_dir (Path): Pasta do rascunho.
        output (Path): Onde gravar.
        work (Path): Pasta de trabalho, com os pedaços prontos.
        height (int): Lado menor da prévia, em pixels.
        first (float): Começo, em segundos.
        last (Optional[float]): Fim, em segundos; None vai até o final.
        budget (float): Segundos disponíveis nesta chamada.
        captions (bool): Desenha as legendas.
        media_folders (tuple): Onde procurar a mídia que não está no caminho gravado.

    Returns:
        int: Pedaços que ainda faltam; 0 quando a prévia ficou pronta.
    """
    deadline = time.monotonic() + budget
    timeline = draft_reader.read_draft(draft_dir)
    for path in settle_media(timeline, [Path(folder) for folder in media_folders]):
        print(f"aviso: não aparece na prévia, arquivo não encontrado: {path}")
    fps, canvas, sizes = timeline.fps, preview_canvas(timeline, height), Sizes()
    last = min(last or float("inf"), timeline.duration / MICROSECONDS)
    tracks = [track for track in timeline.tracks if track.kind == "video"]
    work.mkdir(parents=True, exist_ok=True)
    shrink_repeated(tracks, canvas, work)
    for path in {clip.path for track in tracks for clip in track.clips}:
        sizes.of(path)
    spans = cut_points([clip for track in tracks for clip in track.clips], round(first * fps), round(last * fps), fps)
    texts = timeline.captions if captions else []

    def attempt(span):
        """Desenha um pedaço se ainda há tempo.

        Args:
            span (tuple): Quadro inicial e final.

        Returns:
            Optional[Path]: O pedaço, ou None se o tempo acabou.
        """
        if time.monotonic() > deadline - min(SLICE_RESERVE, budget / 2):
            return None
        return render_slice(span, tracks, texts, fps, canvas, sizes, work)

    with ThreadPoolExecutor(WORKERS) as pool:
        slices = list(pool.map(attempt, spans))
    pending = slices.count(None)
    if pending:
        return pending
    write_preview(slices, mix_audio(timeline, spans[0][0] / fps, spans[-1][1] / fps), work, output)
    # Só ficam os pedaços desta versão
    for path in set(work.glob("*.mp4")) - {*slices, output}:
        path.unlink()
    return 0


def main(arguments=None):
    """Linha de comando.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        int: 0 pronto, 1 erro, 2 falta tempo.
    """
    parser = argparse.ArgumentParser(description="Prévia em MP4 de um rascunho do CapCut")
    parser.add_argument("draft", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--height", type=int, default=DEFAULT_HEIGHT)
    parser.add_argument("--from", dest="first", type=float, default=0.0)
    parser.add_argument("--to", dest="last", type=float)
    parser.add_argument("--budget", type=float, default=float("inf"))
    parser.add_argument("--work", type=Path)
    parser.add_argument("--no-captions", action="store_true")
    options = parser.parse_args(arguments)
    if not shutil.which("ffmpeg"):
        print("!! precisa do ffmpeg")
        return 1
    work = (options.work or Path(tempfile.gettempdir()) / f"previa_{options.draft.name}").absolute()
    output = (options.output or work / "previa.mp4").absolute()
    try:
        pending = render(options.draft, output, work, options.height, options.first, options.last, options.budget, not options.no_captions)
    except draft_reader.DraftError as error:
        print(f"!! {error}")
        return 1
    if pending:
        print(f"prévia incompleta: faltam {pending} pedaços (rode de novo)")
        return 2
    print(f"prévia pronta: {output} ({media.duration_of(output):.1f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
