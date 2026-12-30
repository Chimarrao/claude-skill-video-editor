"""Nível de áudio do vídeo inteiro: sobe tudo junto, só até onde a voz aguenta sem distorcer, e prova o resultado.

A voz ganha volume com um limitador que só abaixa, por alguns milissegundos, os raros picos que passariam do teto; no
resto do tempo ela sai idêntica à original, só mais alta. Música e efeitos sobem na mesma medida: a mistura não muda.
Nada de equalizador, compressor ou redução de ruído.

Comparado em 30/12/2026 com a voz real, no mesmo volume final: o loudnorm (ffmpeg-normalize) caiu sozinho no modo dinâmico e
mexeu em quase toda a fala; o Limiter do Pedalboard passou do teto; o alimiter do FFmpeg deu o mesmo volume e o mesmo pico,
mas atrasa o som em 5 ms. A medição é a do FFmpeg (ebur128, norma EBU R128).

Som mono conta como tocado nos dois lados, que é como o vídeo sai: medido num canal só, pareceria 3 dB mais baixo.
"""

import re
import subprocess
from dataclasses import replace
from pathlib import Path

import numpy

# Volume que o YouTube usa de referência, em LUFS: acima disso ele abaixa o vídeo
TARGET_LUFS = -14.0
# Pico real máximo da voz e da mistura, em dBTP: os efeitos somam em cima da voz, e o YouTube ainda converte o som
VOICE_CEILING, MIX_CEILING = -2.0, -1.0
# Limite de esforço: parte do tempo em que o limitador pode agir, e em que pode tirar mais de DEEP_CUT dB
MAX_LIMITED, MAX_DEEP, DEEP_CUT = 0.03, 0.0025, 3.0
# Voz já nivelada sai com este final no nome e não passa pelo processo de novo
LEVELED_SUFFIX = "_nivelada"
# Amostras por bloco do limitador (cerca de 1 ms) e quantas vezes a taxa sobe para enxergar o pico entre duas amostras
BLOCK, OVERSAMPLING = 44, 4
# Quantos blocos antes e depois do pico o volume começa a descer, e quanto ele volta por bloco, em dB
LOOKAHEAD, RELEASE = 8, 0.05
# Diferença aceita na prova de que o resto da voz não mudou (abaixo do ruído de 16 bits)
SAME_SAMPLE = 2e-6
# Som abaixo disto é silêncio, em LUFS
SILENCE = -60.0
# Volume mínimo, em fração, para o som de uma peça de vídeo contar
AUDIBLE = 0.01
# Microssegundos por segundo, a unidade da linha do tempo, e taxa em que a mistura é montada
MICROSECONDS = 1_000_000
MIX_RATE = 48000  # a do vídeo final


class AudioLevelError(Exception):
    """O áudio não passou na prova; nada deve ser entregue com ele."""


def measure(path):
    """Volume percebido e pico real de um arquivo.

    Args:
        path (Path): Arquivo com som.

    Returns:
        tuple: LUFS integrado e pico em dBTP.
    """
    command = ["ffmpeg", "-nostats", "-hide_banner", "-i", str(path), "-map", "0:a:0", "-af", "ebur128=peak=true:dualmono=true", "-f", "null", "-"]
    text = subprocess.run(command, capture_output=True, text=True, check=True).stderr.rsplit("Summary:", 1)[-1]
    loudness, peak = re.search(r"I:\s+(-?[\d.]+|-inf|nan)", text), re.search(r"Peak:\s+(-?[\d.]+|-inf)", text)
    return float(loudness.group(1).replace("nan", "-inf")), float(peak.group(1))


def audio_format(path):
    """Taxa de amostragem e canais.

    Args:
        path (Path): Arquivo com som.

    Returns:
        Optional[tuple]: (taxa, canais), ou None se o arquivo não tem som.
    """
    command = ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate,channels", "-of", "csv=p=0", str(path)]
    values = subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip().strip(",").split(",")
    return (int(values[0]), int(values[1])) if len(values) == 2 else None


def decode(path, rate, channels, start=0.0, duration=None):
    """Lê o som como números de -1 a 1.

    Args:
        path (Path): Arquivo com som.
        rate (int): Amostras por segundo.
        channels (int): Canais.
        start (float): Segundo em que começa.
        duration (Optional[float]): Quantos segundos; None lê até o fim.

    Returns:
        numpy.ndarray: Uma linha por amostra, uma coluna por canal.
    """
    window = f"atrim=start={start:.6f}" + (f":duration={duration:.6f}" if duration else "") + ",asetpts=PTS-STARTPTS"
    if audio_format(path)[1] == 1:
        # O FFmpeg abaixa 3 dB ao passar de mono para estéreo; aqui o mesmo som vai inteiro para cada lado
        channels_out = 1
    else:
        channels_out = channels
    command = ["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-af", window, "-ac", str(channels_out), "-ar", str(rate), "-f", "f32le", "-"]
    samples = numpy.frombuffer(subprocess.run(command, capture_output=True, check=True).stdout, "f4").reshape(-1, channels_out)
    return numpy.repeat(samples, channels, axis=1) if channels_out < channels else samples


def encode(samples, rate, path):
    """Grava um WAV de 24 bits.

    Args:
        samples (numpy.ndarray): Uma linha por amostra, uma coluna por canal.
        rate (int): Amostras por segundo.
        path (Path): Arquivo de saída.
    """
    command = ["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(rate), "-ac", str(samples.shape[1]), "-i", "-", "-c:a", "pcm_s24le", str(path)]
    subprocess.run(command, input=samples.astype("f4").tobytes(), check=True)


def peak_envelope(path, rate, channels):
    """Maior pico real de cada bloco, em dB, juntando os canais.

    Args:
        path (Path): Arquivo com som.
        rate (int): Taxa de amostragem do arquivo.
        channels (int): Canais do arquivo.

    Returns:
        numpy.ndarray: Um valor por bloco.
    """
    command = ["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-ar", str(rate * OVERSAMPLING), "-ac", str(channels), "-f", "f32le", "-"]
    width, blocks = BLOCK * OVERSAMPLING * channels, []
    with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        # Em pedaços: na taxa ampliada, um vídeo de 15 minutos não cabe na memória
        while data := process.stdout.read(4 * width * 4000):
            samples = numpy.abs(numpy.frombuffer(data, "f4"))
            padded = numpy.pad(samples, (0, -len(samples) % width))
            blocks.append(padded.reshape(-1, width).max(1))
    return 20 * numpy.log10(numpy.concatenate(blocks) + 1e-9)


def safe_gain(envelope, wanted, ceiling=VOICE_CEILING):
    """Maior ganho, até o desejado, em que o limitador quase não trabalha.

    Args:
        envelope (numpy.ndarray): Picos por bloco, em dB.
        wanted (float): Ganho desejado, em dB.
        ceiling (float): Pico máximo, em dBTP.

    Returns:
        float: O ganho, em dB, em passos de 0.1.
    """
    if wanted <= 0:
        return round(wanted, 1)
    # O ouvido percebe trechos, não blocos soltos: conta em janelas de 10 blocos
    groups = numpy.pad(envelope, (0, -len(envelope) % 10), constant_values=-180).reshape(-1, 10).max(1)
    gain = 0.0
    for step in range(1, int(wanted * 10 + 1e-6) + 1):
        excess = groups + step / 10 - ceiling
        if (excess > 0).mean() > MAX_LIMITED or (excess > DEEP_CUT).mean() > MAX_DEEP:
            break
        gain = step / 10
    return gain


def reduction_curve(envelope, gain, ceiling=VOICE_CEILING):
    """Quanto o limitador abaixa em cada bloco, em dB: desce antes do pico e volta devagar, sem degrau.

    Args:
        envelope (numpy.ndarray): Picos por bloco, em dB.
        gain (float): Ganho que será aplicado, em dB.
        ceiling (float): Pico máximo, em dBTP.

    Returns:
        numpy.ndarray: Redução por bloco; zero onde a voz não é tocada.
    """
    needed = numpy.maximum(envelope + gain - ceiling, 0)
    if not needed.any():
        return needed
    # Cada bloco já olha para os vizinhos: a média suavizada nunca fica abaixo do necessário
    reach = LOOKAHEAD + 1
    held = numpy.lib.stride_tricks.sliding_window_view(numpy.pad(needed, reach), 2 * reach + 1).max(1)
    released, level = numpy.empty_like(held), 0.0
    for index, value in enumerate(held.tolist()):
        level = max(value, level - RELEASE)
        released[index] = level
    window = numpy.hanning(2 * LOOKAHEAD + 3)[1:-1]
    return numpy.convolve(numpy.pad(released, LOOKAHEAD, mode="edge"), window / window.sum(), "valid")


def level_voice(source, target, gain, envelope):
    """Grava a voz mais alta e prova que ela não foi estragada.

    Args:
        source (Path): Voz original.
        target (Path): WAV de saída.
        gain (float): Ganho em dB.
        envelope (numpy.ndarray): Picos por bloco da voz original.

    Returns:
        dict: lufs, peak, limited (parte do tempo em que houve redução) e deepest (maior redução, em dB).
    """
    # Sempre em estéreo: som mono muda de volume de um editor para outro
    rate, channels = audio_format(source)[0], 2
    original = decode(source, rate, channels)
    reduction = reduction_curve(envelope, gain)
    centers = numpy.arange(len(reduction)) * BLOCK + BLOCK / 2
    curve = numpy.interp(numpy.arange(len(original)), centers, reduction)
    encode(original * (10 ** ((gain - curve) / 20))[:, None], rate, target)
    problems = voice_problems(original, decode(target, rate, channels), gain, curve)
    lufs, peak = measure(target)
    if peak > VOICE_CEILING + 0.2:
        problems.append(f"pico de {peak} dBTP")
    if problems:
        raise AudioLevelError(f"{Path(source).name}: " + "; ".join(problems))
    return {"lufs": lufs, "peak": peak, "limited": float((reduction > 0.01).mean()), "deepest": float(reduction.max())}


def voice_problems(original, leveled, gain, curve):
    """Compara a voz nivelada com a original, amostra por amostra.

    Args:
        original (numpy.ndarray): Som original.
        leveled (numpy.ndarray): Som nivelado.
        gain (float): Ganho em dB.
        curve (numpy.ndarray): Redução do limitador por amostra, em dB.

    Returns:
        list: Problemas; vazia se está tudo certo.
    """
    if original.shape != leveled.shape:
        return [f"a duração mudou: {len(original)} -> {len(leveled)} amostras"]
    problems = []
    untouched = curve < 1e-9
    difference = numpy.abs(leveled[untouched] - original[untouched] * 10 ** (gain / 20))
    if difference.size and difference.max() > SAME_SAMPLE:
        problems.append(f"trecho sem pico saiu diferente do original (diferença {difference.max():.1e})")
    if numpy.abs(leveled).max() >= 1:
        problems.append("som estourado")
    return problems


def leveled_name(path):
    """Nome do arquivo nivelado.

    Args:
        path (Path): Arquivo original.

    Returns:
        str: O nome.
    """
    return f"{Path(path).stem}{LEVELED_SUFFIX}.wav"


def level_sources(sources, folder):
    """Nivela as vozes de um vídeo: a primeira decide o volume e as outras chegam nele.

    Args:
        sources (list): Arquivos, a narração principal primeiro.
        folder (Path): Onde gravar.

    Returns:
        tuple: Arquivo novo por original (dict), ganho da principal em dB e resultado de cada um (dict por nome).
    """
    folder.mkdir(parents=True, exist_ok=True)
    renamed, report, main_gain, goal = {}, {}, 0.0, TARGET_LUFS
    for number, source in enumerate(sources):
        if Path(source).stem.endswith(LEVELED_SUFFIX):
            goal = measure(source)[0] if number == 0 else goal
            continue
        envelope = peak_envelope(source, *audio_format(source))
        gain = safe_gain(envelope, goal - measure(source)[0])
        target = folder / leveled_name(source)
        result = level_voice(source, target, gain, envelope)
        renamed[str(source)], report[Path(source).name] = str(target), {**result, "gain": gain}
        if number == 0:
            main_gain, goal = gain, result["lufs"]
    return renamed, main_gain, report


def voice_paths(timeline):
    """Arquivos de voz da linha do tempo, do mais usado para o menos usado.

    Args:
        timeline (Timeline): Linha do tempo lida do rascunho.

    Returns:
        list: Os caminhos.
    """
    spoken = {}
    for clip in (clip for track in timeline.tracks if track.kind == "audio" and track.name.startswith("narration") for clip in track.clips):
        spoken[clip.path] = spoken.get(clip.path, 0) + clip.duration
    return sorted(spoken, key=spoken.get, reverse=True)


def detach_sound(timeline, folder):
    """Passa o som das peças de vídeo (ex.: uma vinheta com música) para uma trilha de áudio própria.

    Args:
        timeline (Timeline): Linha do tempo; é alterada.
        folder (Path): Onde gravar os sons separados.

    Returns:
        list: Os arquivos de som separados.
    """
    folder.mkdir(parents=True, exist_ok=True)
    detached, clips, template = {}, [], next(track for track in timeline.tracks if track.kind == "audio")
    for clip in (clip for track in timeline.tracks if track.kind == "video" for clip in track.clips):
        if clip.volume < AUDIBLE or clip.is_image or not audio_format(clip.path):
            continue
        if clip.path not in detached:
            detached[clip.path] = None
            if measure(clip.path)[0] > SILENCE:
                detached[clip.path] = str(folder / f"{Path(clip.path).stem}_som.wav")
                rate = audio_format(clip.path)[0]
                encode(decode(clip.path, rate, 2), rate, detached[clip.path])
        if detached[clip.path]:
            clips.append(replace(clip, path=detached[clip.path]))
        clip.volume = 0.0
    if clips:
        timeline.tracks.append(replace(template, name="som das peças", clips=clips))
    return [path for path in detached.values() if path]


def level_timeline(timeline, folder):
    """Nivela todo o som de uma linha do tempo e confere a mistura pronta.

    Args:
        timeline (Timeline): Linha do tempo lida do rascunho; é alterada.
        folder (Path): Onde gravar as vozes niveladas.

    Returns:
        dict: Resultado por voz e o da mistura inteira, em `mistura`.
    """
    voices = voice_paths(timeline)
    if not voices:
        raise AudioLevelError("não achei a trilha da narração (narration)")
    voices += detach_sound(timeline, folder)
    renamed, gain, report = level_sources(voices, folder)
    for track in (track for track in timeline.tracks if track.kind == "audio"):
        for clip in track.clips:
            if clip.path in voices:
                clip.path = renamed.get(clip.path, clip.path)
            else:
                clip.volume *= 10 ** (gain / 20)
    report["mistura"] = check_mix(timeline, folder / "conferencia_da_mistura.wav")
    return report


def render_mix(timeline, output):
    """Soma todas as trilhas de som, como o editor faz.

    Args:
        timeline (Timeline): Linha do tempo.
        output (Path): WAV de saída.
    """
    total = numpy.zeros((round(timeline.duration * MIX_RATE / MICROSECONDS) + MIX_RATE, 2), "f4")
    cache = {}
    for clip in (clip for track in timeline.tracks if track.kind == "audio" for clip in track.clips):
        if clip.speed != 1:
            raise AudioLevelError(f"som com velocidade mudada ainda não é conferido: {Path(clip.path).name}")
        if clip.path not in cache:
            cache[clip.path] = decode(clip.path, MIX_RATE, 2)
        first, length, start = (round(value * MIX_RATE / MICROSECONDS) for value in (clip.source_start, clip.duration, clip.start))
        piece = cache[clip.path][first : first + length] * clip.volume
        for fade, edge in ((clip.fade_in, 1), (clip.fade_out, -1)):
            size = min(round(fade * MIX_RATE / MICROSECONDS), len(piece))
            if size:
                piece[::edge][:size] *= numpy.linspace(0, 1, size, dtype="f4")[:, None]
        piece = piece[: len(total) - start]
        total[start : start + len(piece)] += piece
    if numpy.abs(total).max() >= 1:
        raise AudioLevelError("a soma das trilhas estoura")
    encode(total, MIX_RATE, output)


def check_mix(timeline, output):
    """Gate do som: monta a mistura e reprova pico alto, volume acima da referência do YouTube ou som estourado.

    Args:
        timeline (Timeline): Linha do tempo já nivelada.
        output (Path): WAV com a mistura, para ouvir se quiser.

    Returns:
        dict: lufs e peak.
    """
    render_mix(timeline, output)
    lufs, peak = measure(output)
    if peak > MIX_CEILING:
        raise AudioLevelError(f"a mistura chega a {peak} dBTP; o máximo é {MIX_CEILING}")
    if lufs > TARGET_LUFS + 0.5:
        raise AudioLevelError(f"a mistura está em {lufs} LUFS, acima da referência do YouTube ({TARGET_LUFS})")
    return {"lufs": lufs, "peak": peak}


def describe(report):
    """Resultado em português, uma linha por arquivo.

    Args:
        report (dict): Retorno de level_timeline ou level_sources.

    Returns:
        str: O texto.
    """
    lines = []
    for name, result in report.items():
        extra = f", +{result['gain']:.1f} dB, picos contidos em {result['limited']:.1%} do tempo (até {result['deepest']:.1f} dB)" if "gain" in result else ""
        lines.append(f"  {name}: {result['lufs']:.1f} LUFS, pico {result['peak']:.1f} dBTP{extra}")
    return "\n".join(lines)


def level_draft(draft, voice_files, folder):
    """Nivela o JSON de um rascunho do CapCut: troca a voz pela nivelada e sobe os outros sons na mesma medida.

    Args:
        draft (dict): JSON do rascunho; é alterado.
        voice_files (dict): Nome do arquivo de voz -> caminho, a narração principal primeiro.
        folder (Path): Pasta de mídia do rascunho.

    Returns:
        dict: Resultado por voz. O ganho também fica em `ganho_audio`, no rascunho.
    """
    renamed, gain, report = level_sources(list(voice_files.values()), folder)
    names = {Path(old).name: Path(new).name for old, new in renamed.items()}
    voices = set()
    for material in draft["materials"]["audios"]:
        name = Path(material.get("path") or "").name
        if name in names:
            voices.add(material["id"])
            material["path"] = material["path"][: -len(name)] + names[name]
            material["name"] = names[name]
    factor = 10 ** (gain / 20)
    for segment in (segment for track in draft["tracks"] if track["type"] == "audio" for segment in track["segments"]):
        if segment["material_id"] not in voices:
            segment["volume"] = segment.get("volume", 1.0) * factor
    draft["ganho_audio"] = factor
    return report
