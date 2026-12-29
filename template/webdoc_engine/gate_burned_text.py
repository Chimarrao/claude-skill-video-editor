#!/usr/bin/env python3
"""Gate de texto queimado: nenhum texto, selo ou rabisco de outro YouTuber pode chegar ao vídeo.

São duas travas, as duas obrigatórias (make_spec.py não gera a receita sem elas):

1. AUTOMÁTICA: olha cada clipe do plano a 2 quadros por segundo e procura
     GRANDE   palavra com altura de 4,5% do quadro ou mais (banner, título)
     LEGENDA  linha centralizada na metade de baixo
     SELO     bloco chapado amarelo, laranja, vermelho ou magenta com algo dentro (pílula, >>>, "subscribe")
     RABISCO  traço vermelho feito à mão (sublinhado, seta, círculo)
     PALAVRA  subscribe, inscreva-se, patreon... em qualquer tamanho legível
     SOBREPOSTO  texto pequeno que fica parado enquanto a câmera anda (crédito no canto)
   Só reprova o que foi colocado na edição: etiqueta de equipamento, tela e placa que andam com a cena passam (overlay_check.py).
   Gravação nossa (gravacao_...) não passa por aqui. Achado bloqueia: ou o trecho sai (--apply) ou é liberado, depois de olhar, em ocr_ok.json.
2. VISUAL: --sheets gera folhas de contato de todos os clipes, com a fala embaixo; quem edita OLHA se está limpo e se MOSTRA o que é dito,
   e registra com --approve.
   A aprovação vale só para aquele trecho exato: mudou o clipe, revisa de novo.

Uso:
    gate_burned_text.py [segundos=150]        roda (ou retoma) a parte automática
    gate_burned_text.py --scan D [segundos]   ANTES de escolher trechos: varre a fonte inteira e proíbe o que achar
    gate_burned_text.py --apply               proíbe os trechos reprovados (bad_auto.json); depois, build.py de novo
    gate_burned_text.py --sheets              gera sheets/revisao_N.jpg
    gate_burned_text.py --approve all|1,2,5   registra os clipes já olhados
"""

import csv
import io
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import anchors
import overlay_check
import project
import timeline

# Muda quando as regras mudam: resultados antigos deixam de valer
RULES_VERSION = "4.4"
# Tamanho em que os quadros são analisados
WIDTH, HEIGHT = 1280, 720
# Quadros por segundo na conferência dos clipes e na varredura da fonte inteira
CLIP_FPS = 2
# Quadros por segundo na varredura da fonte inteira
SCAN_FPS = 0.5
# Tamanho dos pedaços da varredura, em segundos
SCAN_CHUNK = 60
# Margem em volta de um quadro reprovado, em segundos
APPLY_MARGIN = 1.1
# Folga em volta de cada achado da varredura, em segundos
SCAN_MARGIN = 2.2
# Folhas de revisão: clipes por folha e quadros por clipe
CLIPS_PER_SHEET = 6
# Quadros conferidos de cada clipe
FRAMES_PER_CLIP = 6
# Palavras típicas de canal, proibidas em qualquer tamanho
CHANNEL_WORDS = re.compile(r"^(subscribe[dr]?|inscrev[ae]r?|inscreva-se|patreon|sponsor(ed)?|patrocinad\w*|suscr[ií]bete|abonnieren)$", re.I)
# Faixas de matiz (OpenCV, 0 a 180) dos selos chapados
BADGE_HUES = {"amarelo/laranja": [(14, 36)], "vermelho": [(0, 6), (173, 180)], "magenta": [(145, 172)]}

# Variação de brilho aceita na cor de um selo, de 0 a 255
MAX_SHADE = 14
# Começo do nome das gravações feitas por nós: nelas todo texto é da própria tela
OWN_FOOTAGE = "gravacao_"
# Página ou terminal: linhas da mesma altura na mesma margem, diferença de altura aceita e folga da margem em pixels
PAGE_LINES, PAGE_HEIGHT_SHARE, PAGE_MARGIN = 3, 0.3, 15
# Palavras pequenas julgadas em cada quadro
SMALL_WORDS = 6

# Resultados já calculados
CACHE_FILE = project.ANIMATION_DIR / "ocr_cache.json"
# Clipes que alguém já olhou
REVIEW_FILE = project.ANIMATION_DIR / "revisao_broll.json"
# Pasta das folhas de contato
SHEETS_DIR = project.ANIMATION_DIR / "sheets"
# Lista dos clipes que estão nas folhas geradas por último
SHEETS_INDEX = SHEETS_DIR / "revisao_folhas.json"
# Trechos proibidos pela varredura
BANNED_FILE = project.ANIMATION_DIR / "bad_auto.json"
# Trechos liberados à mão
ALLOWED_FILE = project.ANIMATION_DIR / "ocr_ok.json"


# ---------- leitura dos quadros ----------
def read_frames(path, start, stop, fps):
    """Gera (instante, quadro BGR). Se nada puder ser lido, para com erro: falha nunca vira aprovação.

    Args:
        path (Path): Caminho do arquivo.
        start (float): Início, em segundos.
        stop (float): Onde a fala para.
        fps (float): Quadros por segundo.

    Yields:
        tuple: Instante e quadro.
    """
    command = ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{max(stop - start, 0.1):.3f}", "-i", str(path)]
    command += ["-vf", f"fps={fps}:start_time=0:round=near,scale={WIDTH}:{HEIGHT}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    process = subprocess.Popen(command, stdout=subprocess.PIPE)
    frame_bytes = WIDTH * HEIGHT * 3
    count = 0
    while len(raw := process.stdout.read(frame_bytes)) == frame_bytes:
        yield round(start + count / fps, 2), np.frombuffer(raw, np.uint8).reshape(HEIGHT, WIDTH, 3)
        count += 1
    process.wait()
    if count == 0:
        raise project.ProjectError(f"não consegui ler {path} em {start:.1f}s; o gate bloqueia")


def same_frame(first, second):
    """True se os quadros são iguais. Compara por blocos de 40 px, para uma legenda pequena não se diluir na média.

    Args:
        first (numpy.ndarray): Um quadro.
        second (numpy.ndarray): O outro.

    Returns:
        bool: True se são iguais.
    """
    difference = cv2.resize(cv2.absdiff(first, second), (WIDTH // 40, HEIGHT // 40), interpolation=cv2.INTER_AREA)
    return difference.max() < 4


# ---------- regras ----------
def read_words(gray):
    """OCR (tesseract) de uma imagem em cinza: lista de (texto, x, y, largura, altura, confiança).

    Args:
        gray (numpy.ndarray): Imagem em cinza.

    Returns:
        list: As palavras.
    """
    _, bitmap = cv2.imencode(".bmp", gray)
    environment = {**os.environ, "OMP_THREAD_LIMIT": "1"}
    result = subprocess.run(["tesseract", "stdin", "-", "--psm", "11", "tsv"], input=bitmap.tobytes(), capture_output=True, env=environment)
    if result.returncode:
        raise project.ProjectError("tesseract falhou: " + result.stderr.decode("utf8", "ignore")[:200])
    words = []
    for row in csv.DictReader(io.StringIO(result.stdout.decode("utf8", "ignore")), delimiter="\t", quoting=csv.QUOTE_NONE):
        text = (row.get("text") or "").strip()
        if text and float(row["conf"]) >= 45:
            words.append((text, int(row["left"]), int(row["top"]), int(row["width"]), int(row["height"]), float(row["conf"])))
    return words


def letters(text):
    """Quantas letras há no texto.

    Args:
        text (str): Texto.

    Returns:
        int: A quantidade.
    """
    return sum(char.isalpha() for char in text)


def group_lines(words):
    """Junta palavras de mesma altura em linhas e separa as que estão longe na horizontal.

    Args:
        words (list): Resultado de read_words.

    Returns:
        list: As linhas.
    """
    rows = []
    for word in sorted(words, key=lambda item: (item[2] + item[4] / 2, item[1])):
        middle = word[2] + word[4] / 2
        for row in rows:
            row_middle = sum(item[2] + item[4] / 2 for item in row) / len(row)
            tallest = max(item[4] for item in row)
            if abs(middle - row_middle) < 0.5 * tallest and 0.5 < word[4] / tallest < 2:
                row.append(word)
                break
        else:
            rows.append([word])
    lines = []
    for row in rows:
        row.sort(key=lambda item: item[1])
        current = [row[0]]
        for word in row[1:]:
            distance = word[1] - (current[-1][1] + current[-1][3])
            if distance > 2.2 * max(word[4], current[-1][4]):
                lines.append(current)
                current = []
            current.append(word)
        lines.append(current)
    return lines


def word_findings(words):
    """Regras GRANDE e PALAVRA.

    Palavra curta exige confiança 80: o OCR "lê" ícones como EAS ou Boa, sempre abaixo de 77.

    Args:
        words (list): Resultado de read_words.

    Returns:
        list: Os achados.
    """
    findings = []
    for text, _, _, width, height, confidence in words:
        needed = 55 if letters(text) >= 5 else 80
        if letters(text) >= 3 and confidence >= needed and height >= 0.045 * HEIGHT and width >= 1.3 * height:
            findings.append(f"GRANDE {text}")
        if height >= 0.018 * HEIGHT and CHANNEL_WORDS.match(text.strip(".,!:;")):
            findings.append(f"PALAVRA {text}")
    return findings


def caption_findings(words):
    """Regra LEGENDA: linha centralizada na metade de baixo, com pelo menos uma palavra lida com segurança.

    Args:
        words (list): Resultado de read_words.

    Returns:
        list: Os achados.
    """
    findings = []
    for line in group_lines([word for word in words if 0.024 * HEIGHT <= word[4] <= 0.2 * HEIGHT]):
        left = line[0][1]
        right = max(word[1] + word[3] for word in line)
        middle = sum(word[2] + word[4] / 2 for word in line) / len(line)
        text = " ".join(word[0] for word in line)
        centered = abs((left + right) / 2 - WIDTH / 2) < 0.06 * WIDTH and right - left > 0.14 * WIDTH
        reliable = max((word[5] for word in line if len(word[0]) >= 3), default=0) >= 70
        if middle > 0.5 * HEIGHT and centered and reliable and letters(text) >= 6:
            findings.append(f"LEGENDA {text[:40]}")
    return findings


def part_of_page(line, lines):
    """True se a linha faz parte de uma coluna de texto: várias outras da mesma altura, começando na mesma margem.

    É o que separa página e terminal de legenda e título, que ficam centralizados ou soltos.

    Args:
        line (list): Palavras da linha.
        lines (list): Todas as linhas do quadro.

    Returns:
        bool: True se faz.
    """
    height = max(word[4] for word in line)
    column = [other for other in lines if other is not line and abs(other[0][1] - line[0][1]) <= PAGE_MARGIN]
    return sum(abs(max(word[4] for word in other) - height) <= PAGE_HEIGHT_SHARE * height for other in column) >= PAGE_LINES


def find_badges(frame):
    """Regra SELO: retângulos de cor viva e chapada com texto ou desenho dentro. Devolve (cor, x, y, largura, altura).

    Args:
        frame (numpy.ndarray): Quadro em BGR.

    Returns:
        list: Os selos.
    """
    hue, saturation, value = cv2.split(cv2.cvtColor(frame, cv2.COLOR_BGR2HSV))
    vivid = (saturation > 165) & (value > 150)
    badges = []
    for name, ranges in BADGE_HUES.items():
        in_hue = np.logical_or.reduce([(hue >= low) & (hue <= high) for low, high in ranges])
        mask = cv2.morphologyEx((in_hue & vivid).astype(np.uint8) * 255, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        for contour in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            x, y, width, height = cv2.boundingRect(contour)
            area = cv2.contourArea(contour)
            if not 0.0025 * WIDTH * HEIGHT <= area <= 0.25 * WIDTH * HEIGHT:
                continue
            if height < 26 or width < 1.25 * height or area < 0.72 * width * height:
                continue
            inside = cv2.cvtColor(frame[y + 3 : y + height - 3, x + 6 : x + width - 6], cv2.COLOR_BGR2GRAY)
            if not inside.size:
                continue
            # Selo é pintado com um tom só; pano, plástico e metal têm sombra
            painted = value[y : y + height, x : x + width][mask[y : y + height, x : x + width] > 0]
            if np.percentile(painted, 85) - np.percentile(painted, 15) > MAX_SHADE:
                continue
            contrast = (np.abs(inside.astype(int) - int(np.median(inside))) > 70).mean()
            if 0.05 < contrast < 0.6:
                badges.append((name, x, y, width, height))
    return badges


def find_scribbles(frame):
    """Regra RABISCO: traço vermelho de caneta, ou seta cheia, sobre tela lisa. Devolve (x, y, largura, altura).

    Args:
        frame (numpy.ndarray): Quadro em BGR.

    Returns:
        list: Os rabiscos.
    """
    hue, saturation, value = cv2.split(cv2.cvtColor(frame, cv2.COLOR_BGR2HSV))
    red = (((hue <= 9) | (hue >= 170)) & (saturation > 140) & (value > 120)).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(red, connectivity=8)
    scribbles = []
    for index in range(1, count):
        x, y, width, height, area = (int(number) for number in stats[index])
        if width < 0.03 * WIDTH or not 4 <= height <= 0.35 * HEIGHT or area < 110:
            continue
        shape = (labels[y : y + height, x : x + width] == index).astype(np.uint8)
        padded = cv2.copyMakeBorder(shape, 1, 1, 1, 1, cv2.BORDER_CONSTANT)
        thickness = 2 * float(cv2.distanceTransform(padded, cv2.DIST_L2, 3).max())
        fill = area / (width * height)
        # Traço de caneta é fino; seta cheia ocupa parte do retângulo; ícone e botão ocupam quase tudo
        pen_stroke = thickness <= 13 and (height <= 14 or fill <= 0.75)
        solid_arrow = area >= 700 and 0.4 < fill < 0.72
        if not (pen_stroke or solid_arrow):
            continue
        top, bottom, left, right = max(0, y - 14), min(HEIGHT, y + height + 14), max(0, x - 14), min(WIDTH, x + width + 14)
        around = frame[top:bottom, left:right][labels[top:bottom, left:right] != index].astype(int)
        colorfulness = np.median(around.max(1) - around.min(1))
        brightness = around.max(1)
        # Em volta tem que ser tela lisa e sem cor (terminal, página): exclui pele, foto e papel de parede
        if colorfulness < 25 and brightness.std() < (90 if pen_stroke else 66) and (pen_stroke or np.median(brightness) < 40):
            scribbles.append((x, y, width, height))
    return scribbles


def locate_findings(frame):
    """Aplica todas as regras a um quadro e diz onde está cada achado.

    Args:
        frame (numpy.ndarray): Quadro em BGR.

    Returns:
        dict: Texto do achado e a caixa dele (x, y, largura, altura).
    """
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    places, small = {}, []
    # Normal e invertido: texto sobre amarelo ou claro só é lido em um dos dois
    for image in (gray, 255 - gray):
        words = read_words(image)
        rows = group_lines(words)
        page = {id(word) for line in rows if part_of_page(line, rows) for word in line}
        for word in words:
            found = word_findings([word])
            if id(word) in page:
                found = [text for text in found if text.startswith("PALAVRA")]
            places.update({text: word[1:5] for text in found})
            if not found and word[5] >= 70 and letters(word[0]) >= 4 and word[4] >= 9:
                small.append(word)
        for line in group_lines([word for word in words if 0.024 * HEIGHT <= word[4] <= 0.2 * HEIGHT]):
            left, top = line[0][1], min(word[2] for word in line)
            box = (left, top, max(word[1] + word[3] for word in line) - left, max(word[2] + word[4] for word in line) - top)
            if not all(id(word) in page for word in line):
                places.update({text: box for text in caption_findings(line)})
    for word in sorted(small, key=lambda item: -item[5])[:SMALL_WORDS]:
        places[f"{overlay_check.SMALL} {word[0]}"] = word[1:5]
    places.update({f"SELO {name} {width}x{height}@{x},{y}": (x, y, width, height) for name, x, y, width, height in find_badges(frame)})
    # Rabisco é regra de tela gravada: numa filmagem, vermelho é objeto
    if overlay_check.is_screen(frame):
        places.update({f"RABISCO {width}x{height}@{x},{y}": (x, y, width, height) for x, y, width, height in find_scribbles(frame)})
    return places


def analyze_frame(frame):
    """Achados de um quadro sozinho, sem repetição e sem o texto pequeno, que precisa do movimento para ser julgado.

    Args:
        frame (numpy.ndarray): Quadro em BGR.

    Returns:
        list: Os achados.
    """
    return sorted(text for text in locate_findings(frame) if not text.startswith(overlay_check.SMALL))


def judge_frame(path, moment, places):
    """Decide se cada achado de um quadro foi colocado na edição ou faz parte da cena.

    Args:
        path (Path): Caminho do arquivo.
        moment (float): Instante do quadro, em segundos.
        places (dict): Resultado de locate_findings.

    Returns:
        list: Tuplas (instante, texto, caixa, veredito).
    """

    def around(margin, fps):
        """Quadros em cinza em volta do instante, e a posição dele na lista.

        Args:
            margin (float): Segundos antes e depois.
            fps (float): Quadros por segundo.

        Returns:
            tuple: Quadros e posição.
        """
        frames = [(time_, cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)) for time_, frame in read_frames(path, max(0, moment - margin), moment + margin, fps)]
        return [gray for _, gray in frames], min(range(len(frames)), key=lambda index: abs(frames[index][0] - moment))

    near = around(overlay_check.BEFORE, overlay_check.FPS)
    moving, wide, judged = overlay_check.camera_moves(*near), None, []
    for text, box in places.items():
        is_small = text.startswith(overlay_check.SMALL)
        # Texto pequeno só importa se for crédito de outro canal, e clipe de banco não tem canal: ali é desenho do próprio clipe
        if is_small and (not moving or timeline.is_stock(Path(path).name)):
            continue
        verdict = overlay_check.judge(*near, box)
        if verdict == overlay_check.UNKNOWN and not is_small:
            wide = wide or around(overlay_check.STEADY_MARGIN, overlay_check.STEADY_FPS)
            if overlay_check.is_steady(*wide, box):
                verdict = overlay_check.STEADY
        judged.append((moment, text, tuple(int(number) for number in box), verdict))
    return judged


def analyze_range(path, start, stop, fps):
    """Analisa um trecho do vídeo e devolve [[instante, achados]] só dos quadros com texto colocado na edição.

    Args:
        path (Path): Caminho do arquivo.
        start (float): Início, em segundos.
        stop (float): Onde a fala para.
        fps (float): Quadros por segundo.

    Returns:
        list: Os quadros com problema.
    """
    if Path(path).name.startswith(OWN_FOOTAGE):
        return []
    distinct, moments, previous = [], [], None
    for moment, frame in read_frames(path, start, stop, fps):
        if previous is None or not same_frame(previous, frame):
            distinct.append((moment, frame.copy()))
            previous = distinct[-1][1]
        # Quadro repetido herda o resultado do igual a ele; senão o trecho ruim sairia curto
        moments.append((moment, len(distinct) - 1))

    def examine(item):
        """Achados julgados de um quadro.

        Args:
            item (tuple): Instante e quadro.

        Returns:
            list: Tuplas (instante, texto, caixa, veredito).
        """
        places = locate_findings(item[1])
        return judge_frame(path, item[0], places) if places else []

    with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
        examined = list(pool.map(examine, distinct))
    # Cada instante conta, mesmo com a tela parada: é a repetição que mostra que o texto ficou ali
    judged = [(moment, *finding[1:]) for moment, index in moments for finding in examined[index]]
    problems = {}
    for moment, text, _, _ in overlay_check.rejected(judged):
        problems.setdefault(moment, set()).add(text)
    return [[moment, sorted(texts)] for moment, texts in sorted(problems.items())]


# ---------- clipes do plano ----------
def load_cache():
    """Resultados já calculados, por ID do vídeo; vazio se as regras mudaram.

    Returns:
        dict: Resultados por vídeo.
    """
    cache = project.read_json(CACHE_FILE, {})
    return cache if cache.get("_v") == RULES_VERSION else {"_v": RULES_VERSION}


def plan_clips():
    """Clipes do plano como (número, letra, ID do vídeo, início, fim).

    Returns:
        list: Os clipes.
    """
    from blocks import SRC

    clips = project.read_json(project.ANIMATION_DIR / "plan.json")["clips"]
    return [(index, clip["src"], SRC[clip["src"]], round(clip["in"], 2), round(clip["out"], 2)) for index, clip in enumerate(clips, start=1)]


def signature(clip):
    """Identidade exata do trecho: vídeo + início + fim.

    Args:
        clip (tuple): Resultado de plan_clips.

    Returns:
        str: A identidade.
    """
    return f"{clip[2]}@{clip[3]:.2f}-{clip[4]:.2f}"


def is_allowed(moment, ranges):
    """True se o instante está num trecho liberado à mão.

    Args:
        moment (float): Instante, em segundos.
        ranges (list): Trechos, como pares (início, fim).

    Returns:
        bool: True se está liberado.
    """
    return any(low <= moment <= high for low, high in ranges)


def check_clips(budget):
    """Roda a parte automática. Devolve (clipes pendentes, achados), com achado = (número, letra, instante, textos).

    Args:
        budget (float): Tempo disponível, em segundos.

    Returns:
        tuple: Clipes pendentes e achados.
    """
    started = time.time()
    cache = load_cache()
    allowed = project.read_json(ALLOWED_FILE, {}).get("ok", {})
    pending, findings = [], []
    for clip in plan_clips():
        number, letter, video_id, start, stop = clip
        key = signature(clip)
        if key not in cache:
            if time.time() - started > budget:
                pending.append(number)
                continue
            cache[key] = analyze_range(project.find_source(video_id), start, stop, CLIP_FPS)
            project.write_json(CACHE_FILE, cache)
        ranges = allowed.get(letter, []) + allowed.get(video_id, [])
        findings += [(number, letter, moment, texts) for moment, texts in cache[key] if not is_allowed(moment, ranges)]
    return pending, findings


def merge_moments(moments, margin):
    """Transforma instantes em intervalos com folga, unindo os que se encostam.

    Args:
        moments (list): Instantes, em segundos.
        margin (float): Folga.

    Returns:
        list: Os intervalos.
    """
    ranges = []
    for moment in sorted(moments):
        start, stop = round(max(0, moment - margin), 1), round(moment + margin, 1)
        if ranges and start <= ranges[-1][1]:
            ranges[-1][1] = stop
        else:
            ranges.append([start, stop])
    return ranges


def ban_ranges(letter, ranges):
    """Acrescenta trechos proibidos da fonte em bad_auto.json (lido pelo blocks.py).

    Args:
        letter (str): Letra da fonte de vídeo.
        ranges (list): Trechos, como pares (início, fim).
    """
    banned = project.read_json(BANNED_FILE, {})
    known = banned.setdefault(letter, [])
    known += [item for item in ranges if item not in known]
    project.write_json(BANNED_FILE, banned)


def scan_source(letter, budget):
    """Varre a fonte inteira e proíbe tudo que tem texto queimado. Devolve quantos pedaços faltam.

    Args:
        letter (str): Letra da fonte de vídeo.
        budget (float): Tempo disponível, em segundos.

    Returns:
        int: Pedaços que faltam.
    """
    from blocks import SRC

    started = time.time()
    path = project.find_source(SRC[letter])
    duration = project.media_duration(path)
    cache = load_cache()
    moments, missing = [], 0
    for start in range(0, int(duration), SCAN_CHUNK):
        key = f"{SRC[letter]}#{start}"
        if key not in cache:
            if time.time() - started > budget:
                missing += 1
                continue
            cache[key] = analyze_range(path, start, min(start + SCAN_CHUNK, duration - 0.2), SCAN_FPS)
            project.write_json(CACHE_FILE, cache)
        moments += [moment for moment, _ in cache[key]]
    if not missing:
        ranges = merge_moments(moments, SCAN_MARGIN)
        ban_ranges(letter, ranges)
        print(f"fonte {letter}: {len(ranges)} trechos proibidos: {ranges}")
    return missing


# ---------- revisão visual ----------
def spoken_phrases():
    """Fala do narrador durante cada clipe, para conferir se a imagem mostra o que está sendo dito.

    Returns:
        dict: Número do clipe e o texto, com o instante na narração.
    """
    words = anchors.load_words()
    clips = project.read_json(project.ANIMATION_DIR / "plan.json")["clips"]
    phrases = {}
    for number, clip in enumerate(clips, start=1):
        inside = " ".join(word["w"] for word in words if clip["t"] - 0.3 <= word["s"] < clip["t"] + clip["dur"])
        phrases[number] = f"{int(clip['t'] // 60)}:{int(clip['t'] % 60):02d}  {inside}"
    return phrases


def caption_font():
    """Fonte da faixa com a fala. A embutida do Pillow não tem acentos, então fica por último.

    Returns:
        FreeTypeFont: A primeira fonte do sistema que existir, no Linux ou no Mac.
    """
    for name in ("DejaVuSans.ttf", "Arial Unicode.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(name, 22)
        except OSError:
            continue
    return ImageFont.load_default(size=22)


def caption_strip(width, text):
    """Faixa com a fala, para ficar embaixo dos quadros do clipe.

    Args:
        width (int): Largura, em pixels.
        text (str): A fala.

    Returns:
        ndarray: A faixa, em BGR.
    """
    strip = Image.new("RGB", (width, 40), (20, 20, 20))
    ImageDraw.Draw(strip).text((10, 6), text, font=caption_font(), fill=(255, 210, 60))
    return np.asarray(strip)[:, :, ::-1]


def make_sheets():
    """Gera as folhas de contato com todos os clipes do plano. Devolve os caminhos.

    Returns:
        list: Os caminhos.
    """
    SHEETS_DIR.mkdir(exist_ok=True)
    clips, spoken = plan_clips(), spoken_phrases()
    paths = []
    for page in range(0, len(clips), CLIPS_PER_SHEET):
        rows = []
        for clip in clips[page : page + CLIPS_PER_SHEET]:
            number, letter, video_id, start, stop = clip
            fps = max(FRAMES_PER_CLIP / (stop - start), 0.05)
            frames = [frame for _, frame in read_frames(project.find_source(video_id), start, stop - 0.05, fps)][:FRAMES_PER_CLIP]
            thumbs = [cv2.resize(frame, (480, 270), interpolation=cv2.INTER_AREA) for frame in frames]
            thumbs += [np.zeros((270, 480, 3), np.uint8)] * (FRAMES_PER_CLIP - len(thumbs))
            row = np.hstack(thumbs)
            cv2.rectangle(row, (0, 0), (210, 30), (0, 0, 0), -1)
            cv2.putText(row, f"g{number:02d} {letter} {start:.0f}s", (6, 22), 0, 0.7, (255, 255, 255), 2)
            rows += [row, caption_strip(row.shape[1], spoken[number])]
        path = SHEETS_DIR / f"revisao_{page // CLIPS_PER_SHEET + 1}.jpg"
        cv2.imwrite(str(path), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 82])
        paths.append(path)
    project.write_json(SHEETS_INDEX, [signature(clip) for clip in clips])
    return paths


def approve(selection):
    """Registra como olhados os clipes `all` ou `1,2,5`. Só aceita clipe que está nas folhas atuais.

    Args:
        selection (str): all ou números separados por vírgula.

    Returns:
        int: Quantidade de clipes.
    """
    chosen = [clip for clip in plan_clips() if selection == "all" or str(clip[0]) in selection.split(",")]
    seen = set(project.read_json(SHEETS_INDEX, []))
    unseen = [clip[0] for clip in chosen if signature(clip) not in seen]
    if unseen:
        raise project.ProjectError(f"clipes {unseen} não estão nas folhas atuais: rode --sheets e olhe antes de aprovar")
    reviewed = set(project.read_json(REVIEW_FILE, [])) | {signature(clip) for clip in chosen}
    project.write_json(REVIEW_FILE, sorted(reviewed), indent=0)
    return len(chosen)


def unreviewed_clips():
    """Números dos clipes que ninguém olhou ainda.

    Returns:
        list: Os números.
    """
    reviewed = set(project.read_json(REVIEW_FILE, []))
    return [clip[0] for clip in plan_clips() if signature(clip) not in reviewed]


def blocking_problems():
    """O que impede gerar o rascunho agora (usa só o que já foi calculado). Lista vazia = liberado.

    Returns:
        list: Os problemas.
    """
    pending, findings = check_clips(0)
    problems = []
    if pending:
        problems.append(f"texto queimado: clipes {pending} ainda não conferidos (gate_burned_text.py)")
    problems += [f"texto queimado no clipe {number}, fonte {letter} em {moment:.1f}s: {texts[0]}" for number, letter, moment, texts in findings[:5]]
    unseen = unreviewed_clips()
    if unseen:
        problems.append(f"clipes sem revisão visual: {unseen} (--sheets, OLHAR, --approve)")
    return problems


def main():
    """Linha de comando: 0 = aprovado, 1 = reprovado, 2 = falta tempo (rodar de novo).

    Returns:
        int: 0 aprovado, 1 reprovado, 2 falta tempo.
    """
    arguments = sys.argv[1:]
    numbers = [float(item) for item in arguments if re.fullmatch(r"\d+(\.\d+)?", item)]
    budget = numbers[-1] if numbers and "--approve" not in arguments else 150
    if "--sheets" in arguments:
        print("\n".join(str(path) for path in make_sheets()))
        return 0
    if "--approve" in arguments:
        print("clipes aprovados:", approve(arguments[arguments.index("--approve") + 1]))
        return 0
    if "--scan" in arguments:
        missing = scan_source(arguments[arguments.index("--scan") + 1], budget)
        if missing:
            print(f"faltam {missing} pedaços: rode de novo")
        return 2 if missing else 0
    pending, findings = check_clips(budget)
    print(f"GATE TEXTO QUEIMADO: {len(pending)} clipes pendentes, {len(findings)} achados")
    for number, letter, moment, texts in findings:
        print(f"  g{number:02d} fonte {letter} {moment:.1f}s: {' | '.join(texts)[:150]}")
    if "--apply" in arguments:
        for letter in {finding[1] for finding in findings}:
            ban_ranges(letter, merge_moments([finding[2] for finding in findings if finding[1] == letter], APPLY_MARGIN))
        print("trechos proibidos gravados: rode build.py de novo")
    if findings:
        return 1
    return 2 if pending else 0


if __name__ == "__main__":
    project.run_cli(main)
