"""Biblioteca comum do tipo NEWS (só cortes): ffmpeg/ffprobe, áudio em numpy, correlação cruzada (GCC-PHAT), descoberta de arquivos do episódio,
medição de loudness e caminhos de trabalho. Só numpy (sem scipy)."""

import glob, json, os, re, subprocess
import numpy as np

SR_XC = 16000  # taxa usada nas correlações e nas energias


def run(cmd, **kw):
    """subprocess.run com captura de texto; levanta erro com a saída do ffmpeg se falhar.

    Args:
        cmd (list): Comando e argumentos.
        **kw (Any): Opções extras do subprocess.run.

    Returns:
        subprocess.CompletedProcess: O resultado.
    """
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, cmd[:4]))}… falhou:\n{r.stderr[-1500:]}")
    return r


def probe(path):
    """ffprobe em JSON (streams + format).

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        dict: Os dados do arquivo.
    """
    r = run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path])
    return json.loads(r.stdout)


def duration(path):
    """Duração em segundos do arquivo.

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        float: Segundos.
    """
    return float(probe(path)["format"]["duration"])


def video_info(path):
    """(largura, altura, fps) do primeiro stream de vídeo.

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        tuple: Largura, altura e quadros por segundo.
    """
    for s in probe(path)["streams"]:
        if s["codec_type"] == "video":
            n, d = s["r_frame_rate"].split("/")
            return s["width"], s["height"], float(n) / float(d)
    raise RuntimeError("sem vídeo")


def load_mono(path, start=0.0, dur=None, sr=SR_XC, stream="a:0"):
    """Áudio mono float32 em `sr` Hz (trecho opcional), via ffmpeg.

    Args:
        path (Path): Caminho do arquivo.
        start (float): Início, em segundos.
        dur (float): Duração, em segundos.
        sr (int): Amostras por segundo.
        stream (str): Faixa de áudio, na notação do ffmpeg.

    Returns:
        numpy.ndarray: As amostras.
    """
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}"]
    if dur:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += ["-i", path, "-map", stream, "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def gcc_phat(a, b, sr=SR_XC, max_ms=500.0):
    """Atraso (ms) de `b` em relação a `a` por GCC-PHAT (robusto a EQ/redução de ruído) + pico normalizado (0..1).
    Positivo = o conteúdo de `b` aparece DEPOIS do mesmo conteúdo em `a`.

    Args:
        a (numpy.ndarray): Som de referência.
        b (numpy.ndarray): Som comparado.
        sr (int): Amostras por segundo.
        max_ms (float): Maior atraso procurado, em milissegundos.

    Returns:
        tuple: Atraso e confiança.
    """
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    A, B = np.fft.rfft(a, n), np.fft.rfft(b, n)
    R = B * np.conj(A)
    R /= np.maximum(np.abs(R), 1e-12)
    cc = np.fft.irfft(R, n)
    m = int(sr * max_ms / 1000)
    cc = np.concatenate((cc[-m:], cc[: m + 1]))
    k = int(np.argmax(np.abs(cc)))
    peak = float(np.abs(cc[k]) / (np.median(np.abs(cc)) * 20 + 1e-12))
    # refinamento parabólico
    if 0 < k < len(cc) - 1:
        y0, y1, y2 = abs(cc[k - 1]), abs(cc[k]), abs(cc[k + 1])
        den = y0 - 2 * y1 + y2
        frac = 0.5 * (y0 - y2) / den if den else 0.0
    else:
        frac = 0.0
    return float((k - m + frac) * 1000.0 / sr), float(min(1.0, peak / 10))


def sync_points(total_duration, window_s=20.0):
    """3 pontos (início, meio, fim) para medir sincronia, evitando as pontas exatas.

    Args:
        total_duration (float): Duração do arquivo, em segundos.
        window_s (float): Tamanho do trecho medido, em segundos.

    Returns:
        list: Os instantes.
    """
    j = min(window_s, total_duration / 4)
    return [total_duration * 0.03, total_duration * 0.5 - j / 2, max(0.0, total_duration * 0.97 - j)]


def measure_offset(path_a, path_b, total_duration, window_s=20.0, stream_a="a:0", stream_b="a:0"):
    """Atraso (ms) de B em relação a A em 3 pontos: lista de (t, atraso_ms, confiança).

    Args:
        path_a (Path): Arquivo de referência.
        path_b (Path): Arquivo comparado.
        total_duration (float): Duração do arquivo, em segundos.
        window_s (float): Tamanho do trecho medido, em segundos.
        stream_a (str): Faixa do primeiro.
        stream_b (str): Faixa do segundo.

    Returns:
        list: As medidas.
    """
    out = []
    for t in sync_points(total_duration, window_s):
        a = load_mono(path_a, t, window_s, stream=stream_a)
        b = load_mono(path_b, t, window_s, stream=stream_b)
        n = min(len(a), len(b))
        d, c = gcc_phat(a[:n], b[:n])
        out.append((round(t, 1), round(d, 2), round(c, 2)))
    return out


def loudness(path, stream="a:0"):
    """Loudness integrado (LUFS), pico verdadeiro (dBTP) e LRA via ebur128.

    Args:
        path (Path): Caminho do arquivo.
        stream (str): Faixa de áudio, na notação do ffmpeg.

    Returns:
        dict: I, TP e LRA.
    """
    r = subprocess.run(
        ["ffmpeg", "-nostats", "-i", path, "-map", stream, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True
    )
    t = r.stderr[r.stderr.rfind("Summary:") :]
    i = float(re.search(r"I:\s+(-?[\d.]+) LUFS", t).group(1))
    tp = float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", t).group(1))
    lra = float(re.search(r"LRA:\s+([\d.]+) LU", t).group(1))
    return dict(I=i, TP=tp, LRA=lra)


def find_candidates(episode_dir):
    """Vídeo bruto (.mov que não termina em -limpo/-limpo-auto) e áudio tratado (.wav/.WAV) da pasta do episódio. PRONTO.mp4, thumbs e *-limpo.mov antigos são ignorados.

    Args:
        episode_dir (Path): Pasta do episódio.

    Returns:
        tuple: Vídeos e áudios.
    """
    vids = [f for f in glob.glob(os.path.join(episode_dir, "*")) if f.lower().endswith(".mov") and not re.search(r"-limpo(-auto)?\.mov$", f, re.I)]
    wavs = [f for f in glob.glob(os.path.join(episode_dir, "*")) if f.lower().endswith(".wav")]
    return sorted(vids), sorted(wavs)


def work_dir(episode_dir):
    """Pasta de trabalho do episódio (`work/`): relatórios, transcrição, cortes.

    Args:
        episode_dir (Path): Pasta do episódio.

    Returns:
        str: A pasta.
    """
    w = os.path.join(episode_dir, "work")
    os.makedirs(w, exist_ok=True)
    return w


def mmss(t):
    """Segundos -> m:ss.cc

    Args:
        t (float): Instante, em segundos.

    Returns:
        str: O tempo.
    """
    return f"{int(t // 60)}:{t % 60:05.2f}"


def filter_file_option():
    """Opção do ffmpeg que lê o filtro de um arquivo: mudou de nome na versão 7.

    Returns:
        str: A opção.
    """
    version = re.search(r"ffmpeg version n?(\d+)", run(["ffmpeg", "-version"]).stdout)
    # Compilação sem número de versão é recente
    return "-filter_complex_script" if version and int(version.group(1)) < 7 else "-/filter_complex"
