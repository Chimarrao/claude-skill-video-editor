#!/usr/bin/env python3
"""Filtro visual de B-roll: classifica quadros e aponta jogo, pessoa, vídeo muito editado, monitor filmado e tela preta.

Precisa de torch e transformers (venv_align) e do tesseract. Uso, dentro de animacao/:
    classify_frames.py --clips                                    confere os clipes já escolhidos (src/videos/clip_NN.mp4)
    classify_frames.py --video ARQ.mp4 [--start 0 --end 1800]     varre um vídeo e lista os trechos limpos

Em vídeo sobre jogos ou benchmarks, `BROLL_ALLOW = ("game", "text_edited")` no plan_data.py libera essas categorias.
Sai com 1 se algum clipe for reprovado.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

# Modelo que compara imagem e texto
MODEL_NAME = "openai/clip-vit-base-patch32"
# Frases que descrevem cada categoria para o modelo, que só entende inglês
PROMPTS = {
    "desktop": ("a screenshot of an operating system desktop with windows and icons", "a screenshot of a computer software user interface", "a tablet or phone operating system screen"),
    "game": ("a video game with a character, health bar and combo counter", "a 3D video game scene"),
    "person": ("a close-up of a person's face", "a person talking to the camera", "a webcam video of people"),
    "text_edited": ("a youtube video with a big title text overlay", "a slide with large captions and subtitles text", "a thumbnail with text"),
    "camera_monitor": ("a photo of a CRT monitor on a desk filmed with a camera", "a hand holding a device in a room"),
    "black": ("a black screen", "a blank white screen"),
}
# Fração dos quadros de cada categoria a partir da qual o clipe reprova
MAX_FRACTIONS = {"game": 0.15, "person": 0.15, "text_edited": 0.25, "camera_monitor": 0.40, "black": 0.30}
# Categorias que o plan_data.py pode liberar
ALLOWABLE = ("game", "text_edited")
# Cortes por minuto a partir dos quais o vídeo é editado demais
MAX_CUTS = 14
# Diferença entre quadros que conta como corte de cena
SCENE_CUT = 0.35
# Rosto: altura mínima em relação ao quadro, e a nota de pessoa quando ele aparece
MIN_FACE, FACE_SCORE = 0.07, 0.9
# Texto grande é título ou legenda; interface de sistema tem texto pequeno
MIN_TEXT_HEIGHT, MIN_TEXT_CONFIDENCE, MANY_WORDS = 0.045, 70, 3
# Quadros classificados de cada vez
BATCH = 16
# Largura dos quadros extraídos, em pixels
FRAME_WIDTH = 448
# Segundos entre os quadros conferidos
CLIP_STEP = 2.0


@dataclass
class Frame:
    """Quadro classificado."""

    t: float
    cat: str
    ocr: int
    scores: dict

    def as_dict(self):
        """Formato do relatório.

        Returns:
            dict: Os dados do quadro.
        """
        return {"t": self.t, "cat": self.cat, "ocr": self.ocr, **{name: round(value, 2) for name, value in self.scores.items()}}


class Classifier:
    """Compara imagens com as frases das categorias."""

    def __init__(self):
        """Carrega o modelo e prepara as frases."""
        import torch
        from transformers import CLIPModel, CLIPProcessor

        self.torch = torch
        self.model = CLIPModel.from_pretrained(MODEL_NAME).eval()
        self.processor = CLIPProcessor.from_pretrained(MODEL_NAME)
        self.owners = [name for name, phrases in PROMPTS.items() for _ in phrases]
        phrases = [phrase for group in PROMPTS.values() for phrase in group]
        with torch.no_grad():
            features = self.model.get_text_features(**self.processor(text=phrases, return_tensors="pt", padding=True))
        self.text = features / features.norm(dim=-1, keepdim=True)

    def __call__(self, images):
        """Nota de 0 a 1 em cada categoria, por imagem.

        Args:
            images (list): Quadros.

        Returns:
            list: Notas de cada quadro, por categoria.
        """
        with self.torch.no_grad():
            features = self.model.get_image_features(**self.processor(images=images, return_tensors="pt"))
            features = features / features.norm(dim=-1, keepdim=True)
            rows = (100 * features @ self.text.T).softmax(-1).numpy()
        return [{name: sum(float(value) for value, owner in zip(row, self.owners) if owner == name) for name in PROMPTS} for row in rows]


# ---------- medidas de um quadro ----------
def has_face(path):
    """Há um rosto de frente no quadro? O modelo não vê rostos pequenos.

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        bool: True se há um rosto.
    """
    import cv2

    gray = cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2GRAY)
    size = max(24, int(gray.shape[0] * MIN_FACE))
    detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    return len(detector.detectMultiScale(gray, 1.1, 6, minSize=(size, size))) > 0


def count_large_words(tsv, height):
    """Palavras grandes na saída do tesseract.

    Args:
        tsv (str): Saída do tesseract em colunas.
        height (int): Altura, em pixels.

    Returns:
        int: Quantidade de palavras.
    """
    rows = [line.split("\t") for line in tsv.splitlines()[1:]]
    return sum(len(row) >= 12 and len(row[11].strip()) >= 2 and float(row[10]) > MIN_TEXT_CONFIDENCE and int(row[9]) > MIN_TEXT_HEIGHT * height for row in rows)


def read_words(path):
    """Saída do tesseract para um quadro.

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        str: O texto em colunas.
    """
    return subprocess.run(["tesseract", str(path), "-", "-l", "eng+por", "--psm", "11", "tsv"], capture_output=True, text=True).stdout


def decide(scores, words, face):
    """Categoria final do quadro: rosto manda, e muito texto grande vira vídeo editado. Devolve (categoria, notas).

    Args:
        scores (dict): Notas por categoria.
        words (int): Palavras grandes no quadro.
        face (bool): Há um rosto no quadro.

    Returns:
        tuple: Categoria e notas.
    """
    if face:
        scores = {**scores, "person": max(scores["person"], FACE_SCORE)}
    best = "person" if scores["person"] >= FACE_SCORE else max(scores, key=scores.get)
    return "text_edited" if words >= MANY_WORDS and best == "desktop" else best, scores


# ---------- vídeo ----------
def sample(video, start, end, step, folder):
    """Extrai um quadro a cada `step` segundos: [(instante, arquivo)].

    Args:
        video (Path): Arquivo de vídeo.
        start (float): Início, em segundos.
        end (float): Fim, em segundos.
        step (float): Intervalo entre as amostras, em segundos.
        folder (Path): Pasta.

    Returns:
        list: Pares (instante, arquivo).
    """
    frames, moment = [], start
    while moment < end:
        path = Path(folder) / f"q_{int(moment * 100):08d}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{moment:.2f}", "-i", str(video), "-frames:v", "1", "-vf", f"scale={FRAME_WIDTH}:-2", str(path)], capture_output=True)
        if path.exists():
            frames.append((moment, path))
        moment += step
    return frames


def analyze(video, start, end, step, classify, use_ocr=True):
    """Classifica os quadros amostrados de um trecho.

    Args:
        video (Path): Arquivo de vídeo.
        start (float): Início, em segundos.
        end (float): Fim, em segundos.
        step (float): Intervalo entre as amostras, em segundos.
        classify (Classifier): Classificador de quadros.
        use_ocr (bool): Lê também o texto do quadro.

    Returns:
        list: Quadros classificados.
    """
    found = []
    with tempfile.TemporaryDirectory() as folder:
        frames = sample(video, start, end, step, folder)
        for first in range(0, len(frames), BATCH):
            batch = frames[first : first + BATCH]
            notes = classify([Image.open(path).convert("RGB") for _, path in batch])
            for (moment, path), scores in zip(batch, notes):
                words = count_large_words(read_words(path), Image.open(path).size[1]) if use_ocr else 0
                kind, scores = decide(scores, words, has_face(path))
                found.append(Frame(moment, kind, words, scores))
    return found


def fractions_of(frames):
    """Fração dos quadros em cada categoria.

    Args:
        frames (list): Quadros amostrados.

    Returns:
        dict: Fração por categoria.
    """
    return {name: sum(frame.cat == name for frame in frames) / max(1, len(frames)) for name in PROMPTS}


def cuts_per_minute(video, start, end):
    """Cortes de cena por minuto.

    Args:
        video (Path): Arquivo de vídeo.
        start (float): Início, em segundos.
        end (float): Fim, em segundos.

    Returns:
        float: Cortes por minuto.
    """
    length = max(1.0, end - start)
    log = subprocess.run(["ffmpeg", "-v", "info", "-ss", str(start), "-t", str(length), "-i", str(video), "-vf", f"select='gt(scene,{SCENE_CUT})',showinfo", "-an", "-f", "null", "-"], capture_output=True, text=True).stderr
    return log.count("pts_time") * 60.0 / length


def media_duration(video):
    """Duração do vídeo em segundos.

    Args:
        video (Path): Arquivo de vídeo.

    Returns:
        float: Duração, em segundos.
    """
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)], capture_output=True, text=True).stdout.strip())


# ---------- decisão ----------
def allowed_categories(path="plan_data.py"):
    """Categorias liberadas pelo BROLL_ALLOW do plan_data.py, lido como texto.

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        set: As categorias.
    """
    source = Path(path).read_text(encoding="utf8") if Path(path).exists() else ""
    match = re.search(r"^BROLL_ALLOW\s*=\s*[\(\[]([^\)\]]*)[\)\]]", source, re.M)
    names = {name.strip(" \"'") for name in match.group(1).split(",")} if match else set()
    return names.intersection(ALLOWABLE)


def should_reject(fractions, cuts, allowed=frozenset()):
    """O clipe não serve?

    Args:
        fractions (dict): Fração dos quadros em cada categoria.
        cuts (float): Cortes de cena por minuto.
        allowed (set): Categorias liberadas.

    Returns:
        bool: True se o clipe deve sair.
    """
    return cuts > MAX_CUTS or any(fractions[name] > limit for name, limit in MAX_FRACTIONS.items() if name not in allowed)


def clean_stretches(frames, min_length):
    """Trechos seguidos só com tela de sistema, sem texto de edição: [(início, fim)].

    Args:
        frames (list): Quadros amostrados.
        min_length (float): Menor duração aceita, em segundos.

    Returns:
        list: Pares (início, fim).
    """
    found, start = [], None
    for frame in frames:
        is_clean = frame.cat == "desktop" and frame.ocr < MANY_WORDS
        if is_clean and start is None:
            start = frame.t
        elif not is_clean and start is not None:
            found.append((start, frame.t))
            start = None
    if start is not None:
        found.append((start, frames[-1].t))
    return [(first, last) for first, last in found if last - first >= min_length]


def check_clips(classify, use_ocr):
    """Confere os clipes do plano. Devolve (relatório, quantos reprovaram).

    Args:
        classify (Classifier): Classificador de quadros.
        use_ocr (bool): Lê também o texto do quadro.

    Returns:
        tuple: Relatório e quantidade de reprovados.
    """
    report, rejected, allowed = [], 0, allowed_categories()
    for number, clip in enumerate(json.loads(Path("src/scenes/broll.json").read_text(encoding="utf8")), 1):
        proxy = Path(f"src/videos/clip_{number:02d}.mp4")
        if not proxy.exists():
            continue
        length = max(2, clip["t_end"] - clip["t_start"])
        fractions, cuts = fractions_of(analyze(proxy, 0, length, CLIP_STEP, classify, use_ocr)), cuts_per_minute(proxy, 0, length)
        failed = should_reject(fractions, cuts, allowed)
        rejected += failed
        shares = " ".join(f"{name}={value * 100:.0f}%" for name, value in fractions.items() if value)
        print(f"{'REPROVA' if failed else 'ok     '} clip {number:02d} {os.path.basename(clip['file'])[:34]:34s} fonte {clip['in']:.0f}-{clip['out']:.0f}s  {shares} cortes/min={cuts:.0f}")
        report.append({"clip": number, "file": clip["file"], **fractions})
    return report, rejected


def scan_video(options, classify):
    """Lista os trechos limpos de um vídeo.

    Args:
        options (argparse.Namespace): Opções da linha de comando.
        classify (Classifier): Classificador de quadros.

    Returns:
        dict: Trechos limpos e os quadros.
    """
    frames = analyze(options.video, options.start, options.end or media_duration(options.video), options.step, classify, not options.skip_ocr)
    clean = clean_stretches(frames, options.min_clean)
    print(f"TRECHOS LIMPOS em {os.path.basename(options.video)} (desktop, sem jogo/pessoa/texto editado; >= {options.min_clean:.0f}s):")
    for start, end in clean:
        print(f"   {start:7.0f}-{end:7.0f}s  ({end - start:.0f}s)  cortes/min={cuts_per_minute(options.video, start, end):.0f}")
    return {"clean": clean, "frames": [frame.as_dict() for frame in frames]}


def main(arguments=None):
    """Confere os clipes, um vídeo ou os dois; devolve 1 se algum clipe reprovar.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        int: 1 se algum clipe reprovar.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clips", action="store_true", help="confere os clipes do plano")
    parser.add_argument("--video", help="vídeo a varrer")
    parser.add_argument("--start", type=float, default=0)
    parser.add_argument("--end", type=float, default=0, help="0 = até o fim")
    parser.add_argument("--step", type=float, default=6, help="segundos entre os quadros")
    parser.add_argument("--min-clean", type=float, default=30, help="menor trecho limpo que interessa")
    parser.add_argument("--skip-ocr", action="store_true", help="não procura texto grande")
    parser.add_argument("--json", help="grava o relatório neste arquivo")
    options = parser.parse_args(arguments)
    if not options.clips and not options.video:
        parser.error("use --clips ou --video")
    classify, report, rejected = Classifier(), [], 0
    if options.clips:
        report, rejected = check_clips(classify, not options.skip_ocr)
    if options.video:
        report = scan_video(options, classify)
    if options.json:
        Path(options.json).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf8")
    return 1 if rejected else 0


if __name__ == "__main__":
    sys.exit(main())
