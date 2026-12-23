#!/usr/bin/env python3
"""Gate dos quadros: extrai quadros da animação renderizada, compõe sobre o B-roll como ficará no CapCut, mede e monta folhas para olhar.

Uso, dentro de animacao/, depois do render e do spec_from_plan.py:
    python gate_frames.py [--overlay output/project.mov] [--spec capcut_spec.json] [--step 20] [--max-frames 400]

Amostras: logo depois de cada entrada, no meio de cada clipe, na entrada e na saída de cada cena, e a cada --step segundos.

 F1 borda           conteúdo encostando na borda do quadro
 F2 gigante         um elemento que ocupa boa parte do quadro
 F3 avatar          conteúdo no canto reservado ao avatar
 F4 sobre o clipe   animação aparecendo por cima do B-roll (rótulo leve pode)
 F5 janela vazia    nada na tela onde o plano diz que há animação
 F6 clipe vazio     B-roll preto ou liso
 F7 pop-in          item que já nasce pronto, sem animação de entrada
 F8 último item     o último item de cada grafo aparece mesmo

Grava qa/frames/*.png, qa/sheet_NN.png e qa/gate_frames.json, e sai com 1 se houver erro.
Os números não substituem os olhos: abra as folhas antes de entregar.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "common")]

from background import IMAGE as DEFAULT_BACKGROUND  # noqa: E402
from frame_rules import is_empty_footage, is_item_card  # noqa: E402

# Tamanho do vídeo, em pixels
WIDTH, HEIGHT = 1920, 1080
# Canto do avatar: a partir deste ponto até a borda
AVATAR_LEFT, AVATAR_TOP = 1680, 840
# Transparência a partir da qual um pixel conta como visível
VISIBLE_ALPHA = 16
# Distância da borda, em pixels, que conta como encostado
EDGE = 6
# Fração do quadro a partir da qual um elemento é gigante
MAX_COMPONENT = 0.22
# Pixels tolerados na zona do avatar
MAX_AVATAR_PIXELS = 200
# Fração visível: abaixo da primeira a cena está vazia; acima da segunda há animação sobre o clipe
EMPTY_COVER, CLIP_COVER = 0.003, 0.005
# Cenas que ocupam a tela inteira de propósito
FULL_KINDS = ("impact", "section", "broll")
# Segundos mínimos entre duas amostras
MIN_SPACING = 0.8
# Itens conferidos na busca por pop-in, e quantos reprovam
MAX_POP_CHECKS, MAX_POPS = 60, 6
# Pixels novos para considerar que um item apareceu
MIN_ITEM_PIXELS, MIN_POP_PIXELS = 600, 3000
# Fundo usado quando não há vídeo de preenchimento
PLAIN_BACKGROUND = (8, 20, 12)
# Folha de contato: colunas, linhas e tamanho de cada quadro
SHEET_COLUMNS, SHEET_ROWS, CELL = 3, 4, (640, 360)


@dataclass
class Render:
    """A animação renderizada e o que o plano diz sobre ela."""

    overlay: str
    plan: dict
    scenes: list
    events: dict
    clips: list
    filler: str = None
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def fail(self, moment, message):
        """Anota um erro.

        Args:
            moment (float): Instante, em segundos.
            message (str): Texto mostrado ao usuário.
        """
        self.errors.append(f"{moment:7.1f}s  {message}")

    def warn(self, moment, message):
        """Anota um aviso.

        Args:
            moment (float): Instante, em segundos.
            message (str): Texto mostrado ao usuário.
        """
        self.warnings.append(f"{moment:7.1f}s  {message}")

    def clip_at(self, moment):
        """Clipe na tela neste instante, ou None.

        Args:
            moment (float): Instante, em segundos.

        Returns:
            Optional[dict]: O clipe, ou None.
        """
        return next((clip for clip in self.clips if clip["t_start"] <= moment < clip["t_start"] + clip_length(clip)), None)

    def scene_at(self, moment):
        """(id, tipo) da cena neste instante.

        Args:
            moment (float): Instante, em segundos.

        Returns:
            tuple: Identificador e tipo.
        """
        return next(((name, window[2]) for name, window in self.plan["windows"].items() if window[0] <= moment < window[1] + 0.3), (None, None))

    def in_item_card(self, moment, kind):
        """O instante cai na cartela de abertura de um item?

        Args:
            moment (float): Instante, em segundos.
            kind (str): Tipo.

        Returns:
            bool: True se cai na cartela.
        """
        windows = [window for window in self.plan["windows"].values() if window[0] <= moment < window[1] + 0.3]
        return any(is_item_card(moment, window, kind, self.plan.get("menu_duration", 3.7)) for window in windows)

    def visible(self, moment):
        """Máscara do que está visível na animação, ou None quando não há quadro.

        Args:
            moment (float): Instante, em segundos.

        Returns:
            Optional[numpy.ndarray]: A máscara, ou None.
        """
        frame = read_frame(self.overlay, moment, alpha=True)
        return None if frame is None else np.asarray(frame)[:, :, 3] > VISIBLE_ALPHA

    def visible_pixels(self, moment):
        """Quantidade de pixels visíveis, ou None.

        Args:
            moment (float): Instante, em segundos.

        Returns:
            Optional[int]: A quantidade, ou None.
        """
        mask = self.visible(moment)
        return None if mask is None else int(mask.sum())


# ---------- leitura ----------
def clip_length(clip):
    """Duração do clipe na linha do tempo.

    Args:
        clip (dict): Clipe do plano.

    Returns:
        float: Segundos.
    """
    return (clip["out"] - clip["in"]) / clip["speed"]


def read_frame(path, moment, scale=None, alpha=False):
    """Um quadro do arquivo no instante dado, ou None.

    Args:
        path (Path): Caminho do arquivo.
        moment (float): Instante, em segundos.
        scale (float): Fator de escala.
        alpha (bool): Mantém a transparência.

    Returns:
        Optional[Image]: O quadro, ou None.
    """
    mode = "RGBA" if alpha else "RGB"
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / "frame.png"
        command = ["ffmpeg", "-y", "-v", "error", "-ss", f"{max(moment, 0):.3f}", "-i", str(path), "-frames:v", "1", "-vf", f"scale={scale}" if scale else "null"]
        subprocess.run([*command, *(["-pix_fmt", "rgba"] if alpha else []), str(output)], check=False)
        return Image.open(output).convert(mode) if output.exists() else None


def load_render(folder, overlay, spec_name):
    """Junta os arquivos do projeto.

    Args:
        folder (Path): Pasta do projeto.
        overlay (Path): Vídeo da animação.
        spec_name (str): Arquivo da receita.

    Returns:
        Render: Os dados do projeto.
    """

    def read(name):
        """Um JSON do projeto.

        Args:
            name (str): Nome do arquivo.

        Returns:
            Any: O conteúdo.
        """
        return json.loads((folder / name).read_text(encoding="utf8"))

    spec, events = read(spec_name), read("src/scenes/scene1.meta")["timeEvents"]
    return Render(
        overlay=overlay,
        plan=read("plan.json"),
        scenes=read("src/scenes/scenes.json"),
        events={event["name"]: event["targetTime"] for event in events},
        clips=sorted(spec.get("clips", []), key=lambda clip: clip["t_start"]),
        filler=spec.get("filler"),
    )


# ---------- amostras ----------
def sample_moments(render, step, delay, max_frames):
    """Instantes a conferir e o motivo de cada um: {segundo: motivo}.

    Args:
        render (Render): Dados do render conferido.
        step (float): Intervalo entre as amostras, em segundos.
        delay (float): Espera depois de cada entrada, em segundos.
        max_frames (int): Máximo de quadros.

    Returns:
        dict: Motivo por instante.
    """
    samples = {}
    for name, moment in render.events.items():
        if re.search(r"-g\d+_|-b\d+$", name):
            samples[round(moment + delay, 2)] = f"ev {name}"
        elif name.endswith("-in"):
            samples[round(moment + 0.8, 2)] = f"ev {name}"
        elif name.endswith("-out"):
            samples[round(moment - 0.5, 2)] = f"ev {name}"
    for clip in render.clips:
        samples[round(clip["t_start"] + clip_length(clip) / 2, 2)] = f"clip {os.path.basename(clip['file'])[:24]}"
    duration = render.plan["duration"]
    for number in range(int(duration // step) + 1):
        moment = 5.0 + number * step
        if moment < duration:
            samples.setdefault(round(moment, 2), "regular")
    chosen = []
    for moment in sorted(moment for moment in samples if 0 < moment < duration - 0.1):
        if not chosen or moment - chosen[-1] >= MIN_SPACING:
            chosen.append(moment)
    if len(chosen) > max_frames:
        chosen = [chosen[int(index * len(chosen) / max_frames)] for index in range(max_frames)]
    return {moment: samples[moment] for moment in chosen}


# ---------- conferência de um quadro ----------
def largest_component(mask):
    """Maior elemento contínuo da máscara: (largura, altura, fração do quadro).

    Args:
        mask (numpy.ndarray): True nos pixels visíveis.

    Returns:
        tuple: Largura, altura e fração.
    """
    small = cv2.resize(mask.astype(np.uint8), (WIDTH // 4, HEIGHT // 4), interpolation=cv2.INTER_AREA)
    count, _, stats, _ = cv2.connectedComponentsWithStats((small > 0).astype(np.uint8), connectivity=8)
    if count <= 1:
        return 0, 0, 0.0
    big = stats[1:][stats[1:, cv2.CC_STAT_AREA].argmax()]
    return int(big[cv2.CC_STAT_WIDTH]) * 4, int(big[cv2.CC_STAT_HEIGHT]) * 4, big[cv2.CC_STAT_AREA] / small.size


def check_placement(render, moment, mask, cover):
    """F1, F2 e F3: nada cortado, gigante ou no canto do avatar.

    Args:
        render (Render): Dados do render conferido.
        moment (float): Instante, em segundos.
        mask (numpy.ndarray): True nos pixels visíveis.
        cover (float): Fração visível do quadro.
    """
    scene, kind = render.scene_at(moment)
    rows, columns = np.where(mask)
    left, right, top, bottom = columns.min(), columns.max(), rows.min(), rows.max()
    touches = left < EDGE or top < EDGE or right > WIDTH - 1 - EDGE or bottom > HEIGHT - 1 - EDGE
    if kind not in FULL_KINDS and touches and cover < 0.6:
        render.fail(moment, f"F1 conteúdo encostando/cortado na borda do quadro (cena {scene}, bbox {left},{top}-{right},{bottom})")
    width, height, area = largest_component(mask)
    if kind not in FULL_KINDS and area > MAX_COMPONENT and not render.in_item_card(moment, kind):
        render.fail(moment, f"F2 componente gigante: um elemento ocupa {area * 100:.0f}% do quadro ({width}x{height}px; cena {scene})")
    in_corner = int(mask[AVATAR_TOP:, AVATAR_LEFT:].sum())
    if in_corner > MAX_AVATAR_PIXELS:
        render.fail(moment, f"F3 conteúdo na zona do avatar ({in_corner}px; cena {scene})")


def check_presence(render, moment, cover, clip):
    """F4 e F5: animação só fora dos clipes, e sempre que o plano promete.

    Args:
        render (Render): Dados do render conferido.
        moment (float): Instante, em segundos.
        cover (float): Fração visível do quadro.
        clip (Optional[dict]): Clipe na tela.
    """
    scene, kind = render.scene_at(moment)
    if clip:
        light = any(start <= moment <= end for start, end in render.plan.get("overlay_light", []))
        if cover > CLIP_COVER and not light:
            render.fail(moment, f"F4 animação sobre o clipe de B-roll ({cover * 100:.1f}% do quadro; cena {scene})")
        return
    promised = any(start + 0.2 <= moment <= end - 0.2 for start, end in render.plan.get("life", {}).get(scene, []))
    if promised and kind not in ("empty", "broll") and cover < EMPTY_COVER:
        render.fail(moment, f"F5 janela vazia: o plano diz que há animação em {scene}, mas o quadro está sem overlay")


def background_at(render, moment, clip):
    """O que aparece atrás da animação: o clipe, o preenchimento ou uma cor lisa.

    Args:
        render (Render): Dados do render conferido.
        moment (float): Instante, em segundos.
        clip (Optional[dict]): Clipe na tela.

    Returns:
        Image: O fundo.
    """
    frame = None
    if clip:
        frame = read_frame(clip["file"], clip["in"] + (moment - clip["t_start"]) * clip["speed"], f"{WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,crop={WIDTH}:{HEIGHT}")
    elif render.filler and Path(render.filler).exists():
        frame = read_frame(render.filler, moment % 18.0, f"{WIDTH}:{HEIGHT}")
    elif DEFAULT_BACKGROUND.exists():
        frame = Image.open(DEFAULT_BACKGROUND).convert("RGB").resize((WIDTH, HEIGHT))
    return frame or Image.new("RGB", (WIDTH, HEIGHT), PLAIN_BACKGROUND)


def check_frame(render, moment, output):
    """Confere um instante, grava o quadro composto e devolve a fração visível da animação (None sem quadro).

    Args:
        render (Render): Dados do render conferido.
        moment (float): Instante, em segundos.
        output (Path): Onde gravar.

    Returns:
        Optional[float]: A fração visível, ou None.
    """
    overlay = read_frame(render.overlay, moment, alpha=True)
    if overlay is None:
        render.warn(moment, "overlay sem quadro neste instante")
        return None
    mask, clip = np.asarray(overlay)[:, :, 3] > VISIBLE_ALPHA, render.clip_at(moment)
    cover, background = float(mask.mean()), background_at(render, moment, clip)
    if cover > 0.0005:
        check_placement(render, moment, mask, cover)
    check_presence(render, moment, cover, clip)
    if clip:
        luminance = np.asarray(background.convert("L").resize((192, 108)), dtype=np.float32)
        if is_empty_footage(luminance):
            render.fail(moment, f"F6 clipe com quadro preto/liso ({os.path.basename(clip['file'])[:30]}, média {luminance.mean():.0f}, desvio {luminance.std():.1f})")
    composed = background.convert("RGBA")
    composed.alpha_composite(overlay)
    composed.convert("RGB").resize((1280, 720)).save(output / f"f_{moment:08.2f}.png")
    return cover


# ---------- entradas dos itens ----------
def check_pops(render):
    """F7: item já inteiro no primeiro instante não teve animação de entrada.

    Args:
        render (Render): Dados do render conferido.
    """
    entries = [(name, moment) for name, moment in render.events.items() if re.search(r"-g\d+_", name)][:MAX_POP_CHECKS]
    pops = 0
    for name, moment in entries:
        before, first, settled = (render.visible_pixels(moment + offset) for offset in (-0.05, 0.04, 0.7))
        if None in (before, first, settled):
            continue
        if settled - before > MIN_POP_PIXELS and first - before > 0.8 * (settled - before):
            pops += 1
            render.warn(moment, f"F7 entrada brusca (pop-in sem animação) em {name}")
    if pops > MAX_POPS:
        render.fail(0, f"F7 {pops} entradas bruscas (sem animação de entrada)")


def last_entries(render):
    """Última entrada de cada grafo com duas ou mais: (nome, instante, fim da cena).

    Args:
        render (Render): Dados do render conferido.

    Yields:
        tuple: Nome, instante e fim da cena.
    """
    for scene in render.scenes:
        groups = [(f"{scene['id']}/graph", [name for name in piece["props"].get("events") or [] if name]) for piece in scene.get("pieces", []) if piece["kind"] == "graph"]
        if scene["kind"] == "graph":
            groups.append((scene["id"], [f"{scene['id']}-{item['beat']}" for item in scene["items"] if item.get("beat")]))
        for name, events in groups:
            if len(events) >= 2 and events[-1] in render.events:
                yield name, render.events[events[-1]], render.plan["windows"].get(scene["id"], [0, 0])[1]


def check_last_items(render):
    """F8: a tela ganha conteúdo depois da última entrada de cada grafo.

    Args:
        render (Render): Dados do render conferido.
    """
    missing = 0
    for name, moment, scene_end in last_entries(render):
        if moment + 1.2 > scene_end or render.clip_at(moment) or render.clip_at(moment + 1.2):
            continue
        before, after = render.visible_pixels(moment - 0.15), render.visible_pixels(moment + 1.2)
        if None not in (before, after) and after - before < MIN_ITEM_PIXELS:
            missing += 1
            render.fail(moment, f"F8 o último item de {name} não apareceu (área do overlay {before}→{after}px): item/seta cancelados")
    print(f"F8: {missing} grafos com último item ausente")


# ---------- folhas ----------
def write_sheets(frames, output):
    """Folhas de contato com o tempo de cada quadro e a zona do avatar marcada.

    Args:
        frames (list): Quadros amostrados.
        output (Path): Onde gravar.
    """
    per_sheet = SHEET_COLUMNS * SHEET_ROWS
    corner = [AVATAR_LEFT / 3, AVATAR_TOP / 3, CELL[0] - 1, CELL[1] - 1]
    for first in range(0, len(frames), per_sheet):
        sheet = Image.new("RGB", (SHEET_COLUMNS * CELL[0], SHEET_ROWS * CELL[1]), (20, 20, 20))
        for index, path in enumerate(frames[first : first + per_sheet]):
            cell = Image.open(path).resize(CELL)
            draw = ImageDraw.Draw(cell)
            draw.rectangle([0, 0, 118, 22], fill=(0, 0, 0))
            draw.text((6, 5), path.stem[2:].lstrip("0") + "s", fill=(255, 255, 0))
            draw.rectangle(corner, outline=(255, 60, 60))
            sheet.paste(cell, (index % SHEET_COLUMNS * CELL[0], index // SHEET_COLUMNS * CELL[1]))
        sheet.save(output / f"sheet_{first // per_sheet:02d}.png")


def clean(output):
    """Apaga os quadros e as folhas da rodada anterior.

    Args:
        output (Path): Onde gravar.
    """
    (output / "frames").mkdir(parents=True, exist_ok=True)
    for old in [*(output / "frames").glob("*.png"), *output.glob("sheet_*.png")]:
        old.unlink()


def inspect(render, moments, output):
    """Roda todas as conferências e grava folhas e relatório.

    Args:
        render (Render): Dados do render conferido.
        moments (list): Instantes, em segundos.
        output (Path): Onde gravar.
    """
    clean(output)
    print(f"{len(moments)} quadros para analisar…", flush=True)
    rows = []
    for number, (moment, reason) in enumerate(moments.items(), 1):
        cover = check_frame(render, moment, output / "frames")
        if cover is not None:
            rows.append({"t": moment, "why": reason, "cover": round(cover, 4), "cena": render.scene_at(moment)[0], "clip": bool(render.clip_at(moment))})
        if number % 25 == 0:
            print(f"  {number}/{len(moments)}", flush=True)
    check_pops(render)
    check_last_items(render)
    write_sheets(sorted((output / "frames").glob("f_*.png")), output)
    (output / "gate_frames.json").write_text(json.dumps({"errors": render.errors, "warnings": render.warnings, "frames": rows}, ensure_ascii=False, indent=1), encoding="utf8")


def main(arguments=None):
    """Confere a pasta atual; devolve 1 se houver erro.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        int: 1 se houver erro.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--overlay", default="output/project.mov", help="animação renderizada, com transparência")
    parser.add_argument("--spec", default="capcut_spec.json", help="saída do spec_from_plan.py")
    parser.add_argument("--step", type=float, default=20.0, help="segundos entre as amostras regulares")
    parser.add_argument("--max-frames", type=int, default=400, help="máximo de quadros")
    parser.add_argument("--delay", type=float, default=1.3, help="segundos depois da entrada para amostrar")
    options = parser.parse_args(arguments)
    folder = Path.cwd()
    render = load_render(folder, options.overlay, options.spec)
    moments = sample_moments(render, options.step, options.delay, options.max_frames)
    inspect(render, moments, folder / "qa")
    for warning in render.warnings[:60]:
        print("AVISO ", warning)
    for error in render.errors[:120]:
        print("ERRO  ", error)
    print(f"\nGATE 2 (frames): {'FALHOU' if render.errors else 'OK'} — {len(render.errors)} erro(s), {len(render.warnings)} aviso(s) em {len(moments)} quadros; folhas: {folder / 'qa'}/sheet_*.png")
    return 1 if render.errors else 0


if __name__ == "__main__":
    sys.exit(main())
