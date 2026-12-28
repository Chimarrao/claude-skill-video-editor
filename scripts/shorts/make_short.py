#!/usr/bin/env python3
"""Faz um Short a partir de um vídeo longo: um projeto novo do CapCut, em pé (1080x1920), com o trecho escolhido.

Parte do rascunho do vídeo longo do jeito que o usuário deixou, então cortes, volumes e trocas que ele fez continuam valendo.
O rascunho original só é lido.

    fundo       o do canal, em pé
    B-roll      ampliado no meio da tela, cortando as laterais
    animação    inteira, na largura da tela, por cima do fundo
    título      em cima, texto do CapCut (dá para editar)
    legenda     embaixo do vídeo, texto do CapCut, curta e grande
    ficam fora  avatar, transições, vinheta final e propaganda

Uso: make_short.py <rascunho> --project <vídeo>/animacao --from S --to S --title "TÍTULO" [--name "Short 1 - ..."] [--force]
Os tempos são os do vídeo montado, como o suggest_shorts.py mostra.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "capcut")]
import brand  # noqa: E402
import draft_project  # noqa: E402
import native_captions  # noqa: E402
from draft_format import FPS, MICROSECONDS, PLACEHOLDER, DraftFactory, copy_media, index_materials, new_id, span, to_us  # noqa: E402
from narration_clock import NarrationClock  # noqa: E402

# Tela em pé
WIDTH, HEIGHT = 1080, 1920
# Ampliação do B-roll: 1 é o vídeo inteiro na largura da tela
FOOTAGE_ZOOM = 1.4
# Alturas em meias telas a partir do meio, para cima: base do título, altura de cada linha dele e centro da legenda
TITLE_BOTTOM, TITLE_STEP, CAPTION_Y = 0.48, 0.1, -0.55
# Tamanho da letra do título e da legenda, na unidade do CapCut
TITLE_SIZE, CAPTION_SIZE = 13, 10
# Cor do título, igual ao destaque do canal
TITLE_COLOR = "#ffb000"
# Letras por linha do título, e tamanho máximo de uma legenda
TITLE_LINE, CAPTION_CHARACTERS, CAPTION_WORDS = 18, 20, 4
# O YouTube aceita Short de até 3 minutos
MAX_SECONDS = 180
# Respiro antes da primeira palavra e depois da última, em segundos
LEAD, TAIL = 0.12, 0.35
# Trilhas do vídeo longo que não entram
DROPPED_TRACKS = ("filler", "avatar", "final", "transicoes")


class ShortError(Exception):
    """O Short não pode ser feito; nada foi gravado."""


def vertical_background(project_dir, seconds, output):
    """Vídeo do fundo em pé.

    Args:
        project_dir (Path): Pasta animacao/ do vídeo longo.
        seconds (float): Duração.
        output (Path): Onde gravar.
    """
    with tempfile.TemporaryDirectory() as folder:
        picture = Path(folder) / "fundo.png"
        script = f'source ./env.sh && node "{Path(__file__).resolve().parent / "vertical_background.mjs"}" ./engine "{picture}"'
        result = subprocess.run(["bash", "-c", script], cwd=project_dir, capture_output=True, text=True)
        if not picture.exists():
            raise ShortError(f"não deu para desenhar o fundo: {result.stderr.strip()[-300:]}")
        command = ["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-t", f"{seconds + 1:.2f}", "-i", str(picture), "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", str(output)]
        subprocess.run(command, check=True)


def wrap_title(title, line=TITLE_LINE):
    """Quebra o título em linhas curtas, em maiúsculas.

    Args:
        title (str): O título.
        line (int): Letras por linha.

    Returns:
        str: O título com as quebras.
    """
    words, lines = title.upper().split(), []
    # Menos linhas possível e, com essa quantidade, a mais comprida o mais curta possível: nada de uma palavra sozinha no fim
    for width in range(max(line, *map(len, words)), 0, -1):
        attempt = [""]
        for word in words:
            if attempt[-1] and len(attempt[-1]) + 1 + len(word) > width:
                attempt.append("")
            attempt[-1] = f"{attempt[-1]} {word}".strip()
        if lines and (len(attempt) > len(lines) or max(map(len, attempt)) > width):
            break
        lines = attempt
    return "\n".join(lines)


def style_text(material, size, color=None):
    """Muda o tamanho e a cor de um texto do CapCut.

    Args:
        material (dict): Material de texto; é alterado.
        size (float): Tamanho.
        color (Optional[str]): Cor em #rrggbb; None mantém.
    """
    material["font_size"] = size
    for key in ("content", "base_content"):
        content = json.loads(material[key])
        for style in content["styles"]:
            style["size"] = size
            if color:
                style["fill"]["content"]["solid"]["color"] = [round(int(color[index : index + 2], 16) / 255, 4) for index in (1, 3, 5)]
        material[key] = json.dumps(content, ensure_ascii=False)
    if color:
        material["text_color"] = color


def title_track(title, duration):
    """Trilha com o título, do começo ao fim.

    Args:
        title (str): O título.
        duration (int): Duração, em microssegundos.

    Returns:
        tuple: Trilha e materiais.
    """
    model = json.loads(native_captions.MODEL.read_text(encoding="utf8"))
    text = wrap_title(title)
    material = native_captions.text_material(model["text"], text, [(text, 0, duration / MICROSECONDS)], 0)
    material["type"] = "text"
    style_text(material, TITLE_SIZE, TITLE_COLOR)
    animation = {**deepcopy(model["anim"]), "id": new_id()}
    segment = {**deepcopy(model["segment"]), "id": new_id(), "material_id": material["id"], "extra_material_refs": [animation["id"]], "target_timerange": span(0, duration)}
    segment["clip"]["transform"] = {"x": 0.0, "y": TITLE_BOTTOM + TITLE_STEP * (text.count("\n") + 1) / 2}
    return {**deepcopy(model["track"]), "id": new_id(), "name": "titulo", "segments": [segment]}, {"texts": [material], "material_animations": [animation]}


def caption_track(words, start, duration):
    """Trilha de legendas curtas, no tempo do Short.

    Args:
        words (list): Palavras no tempo do vídeo longo.
        start (float): Começo do Short, em segundos do vídeo longo.
        duration (float): Duração do Short.

    Returns:
        tuple: Trilha e materiais.
    """
    inside = [{"w": word["w"], "s": round(word["s"] - start, 3), "e": round(word["e"] - start, 3)} for word in words if word["s"] >= start - 0.01 and word["e"] <= start + duration + 0.01]
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "t.json"
        source.write_text(json.dumps({"segments": [{"words": inside}]}), encoding="utf8")
        captions = native_captions.build(source, CAPTION_CHARACTERS, CAPTION_WORDS)
    track = captions["tracks"][0]
    for current, following in zip(track["segments"], [*track["segments"][1:], None]):
        current["clip"]["transform"] = {"x": 0.0, "y": CAPTION_Y}
        limit = following["target_timerange"]["start"] if following else to_us(duration)
        current["target_timerange"]["duration"] = min(current["target_timerange"]["duration"], limit - current["target_timerange"]["start"])
    for material in captions["materials"]["texts"]:
        style_text(material, CAPTION_SIZE)
    return track, captions["materials"]


def take_window(draft, start, end):
    """Trilhas do vídeo longo recortadas no trecho, com o tempo começando em zero.

    Args:
        draft (dict): JSON do rascunho do vídeo longo.
        start (int): Começo, em microssegundos.
        end (int): Fim.

    Returns:
        list: As trilhas, sem as que não entram num Short.
    """
    by_id, tracks = index_materials(draft["materials"]), []
    for track in draft["tracks"]:
        if track["type"] == "text" or track.get("name") in DROPPED_TRACKS:
            continue
        pieces = []
        for segment in track["segments"]:
            piece = brand.slice_segment(segment, start, end)
            if piece is None:
                continue
            extras = {by_id[reference][0] for reference in piece.get("extra_material_refs", []) if reference in by_id}
            if track["type"] == "video" and "drafts" in extras:
                continue
            piece["target_timerange"]["start"] -= start
            path = by_id[piece["material_id"]][1].get("path") or ""
            if track["type"] == "video" and not path.endswith(".mov"):
                piece["clip"]["scale"] = {axis: round(value * FOOTAGE_ZOOM, 4) for axis, value in piece["clip"]["scale"].items()}
                piece["common_keyframes"] = [zoomed(group) for group in piece.get("common_keyframes") or []]
            pieces.append(piece)
        if pieces:
            tracks.append({**deepcopy(track), "segments": pieces})
    return tracks


def zoomed(group):
    """Keyframes com a mesma ampliação do B-roll.

    Args:
        group (dict): Lista de keyframes de uma propriedade.

    Returns:
        dict: A lista, ampliada se for de escala.
    """
    if "Scale" not in group["property_type"] and "SCALE" not in group["property_type"]:
        return group
    points = [{**point, "values": [round(value * FOOTAGE_ZOOM, 5) for value in point["values"]]} for point in group["keyframe_list"]]
    return {**group, "keyframe_list": points}


def carry_materials(draft, tracks, materials):
    """Leva para o projeto novo os materiais que as trilhas usam.

    Args:
        draft (dict): JSON do rascunho do vídeo longo.
        tracks (list): Trilhas recortadas.
        materials (dict): Materiais do projeto novo; é alterado.

    Returns:
        set: Arquivos de media/ usados.
    """
    by_id, files, taken = index_materials(draft["materials"]), set(), set()
    for track in tracks:
        for segment in track["segments"]:
            for identifier in (segment["material_id"], *segment.get("extra_material_refs", [])):
                if identifier in taken or identifier not in by_id:
                    continue
                taken.add(identifier)
                group, material = by_id[identifier]
                materials.setdefault(group, []).append(deepcopy(material))
                path = material.get("path") or ""
                if "/media/" in path:
                    files.add(path.rsplit("/media/", 1)[1])
    return files


def make(draft_dir, project_dir, start, end, title, name):
    """Monta o projeto do Short.

    Args:
        draft_dir (Path): Rascunho do vídeo longo.
        project_dir (Path): Pasta animacao/ dele.
        start (float): Começo, em segundos do vídeo montado.
        end (float): Fim.
        title (str): Título na tela.
        name (str): Nome do projeto novo.

    Returns:
        Path: A pasta do projeto.
    """
    draft = json.loads((draft_dir / "draft_info.json").read_text(encoding="utf8"))
    if draft["canvas_config"]["width"] < draft["canvas_config"]["height"]:
        raise ShortError("esse rascunho já é em pé")
    clock = NarrationClock(draft)
    words = clock.words(json.loads((project_dir / "transcription.json").read_text(encoding="utf8")))
    # As pontas vão para o quadro mais próximo, com um respiro que não alcança a palavra vizinha
    before = max([word["e"] for word in words if word["e"] <= start + 0.05], default=0.0)
    after = min([word["s"] for word in words if word["s"] >= end - 0.05], default=draft["duration"] / MICROSECONDS)
    first = round(max(start - LEAD, before, 0) * FPS) / FPS
    last = round(min(end + TAIL, max(after, end)) * FPS) / FPS
    if not 1 < last - first <= MAX_SECONDS:
        raise ShortError(f"o trecho tem {last - first:.0f}s; um Short vai até {MAX_SECONDS}s")
    if clock.has_foreign_voice(first, last):
        raise ShortError("o trecho passa pela propaganda")
    if (draft_project.DRAFTS / name).exists():
        raise ShortError(f"já existe um projeto «{name}»; escolha outro nome ou apague no CapCut")

    tracks = take_window(draft, to_us(first), to_us(last))
    duration = to_us(last - first)
    project = draft_project.prepare_folder(name)
    media = project / "media"
    model = json.loads((project / "draft_info.json").read_text(encoding="utf8"))
    meta = json.loads((project / "draft_meta_info.json").read_text(encoding="utf8"))
    factory = DraftFactory(model)
    background = media / "fundo_vertical.mp4"
    vertical_background(project_dir, last - first, background)
    filler = factory.video_segment(factory.add_video(background.name, last - first + 1, WIDTH, HEIGHT), span(0, duration), span(0, duration))
    for file in carry_materials(draft, tracks, factory.materials):
        copy_media(draft_dir / "media" / file, media / file)
    # Música e outras composições guardam os arquivos nestas pastas
    for folder in ("subdraft", "Resources"):
        if (draft_dir / folder).is_dir():
            shutil.copytree(draft_dir / folder, project / folder, dirs_exist_ok=True)
    texts = [caption_track(words, first, last - first), title_track(title, duration)]
    for _, extra in texts:
        for group, items in extra.items():
            factory.materials.setdefault(group, []).extend(items)
    first_audio = next((index for index, track in enumerate(tracks) if track["type"] == "audio"), len(tracks))
    tracks = [factory.track("filler", [filler]), *tracks[:first_audio], *(track for track, _ in texts), *tracks[first_audio:]]
    draft_project.write_cover({"cover_frame": None, "clips": [{"file": str(background), "in": 0}]}, project / "draft_cover.jpg")
    canvas = {**deepcopy(model["canvas_config"]), "ratio": "9:16", "width": WIDTH, "height": HEIGHT}
    draft_project.save(project, model, name, duration, factory.materials, tracks, meta, canvas_config=canvas)
    missing = missing_media(project)
    if missing:
        raise ShortError(f"faltou mídia no projeto novo: {missing[:3]}")
    return project


def missing_media(project):
    """Arquivos da pasta do projeto que o rascunho cita e não existem.

    Args:
        project (Path): Pasta do projeto.

    Returns:
        list: Os caminhos.
    """
    text = (project / "draft_info.json").read_text(encoding="utf8")
    cited = set(re.findall(r'"path":"([^"]+)"', text))
    return sorted(path for path in cited if path.startswith(PLACEHOLDER) and not Path(path.replace(PLACEHOLDER, str(project))).exists())


def main(arguments=None):
    """Linha de comando.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        int: 1 se não deu para fazer.
    """
    parser = argparse.ArgumentParser(description="Short em pé a partir de um vídeo longo")
    parser.add_argument("draft", type=Path)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--from", dest="start", type=float, required=True)
    parser.add_argument("--to", dest="end", type=float, required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--name")
    parser.add_argument("--force", action="store_true", help="roda mesmo com o CapCut aberto")
    options = parser.parse_args(arguments)
    if not options.force and subprocess.run(["pgrep", "-x", "CapCut"], capture_output=True).returncode == 0:
        print("!! o CapCut está aberto: feche antes, ou use --force")
        return 1
    if not options.title.strip():
        print("!! o título está vazio")
        return 1
    name = options.name or f"Short - {options.title}"
    if os.sep in name:
        print("!! o nome do projeto não pode ter barra")
        return 1
    try:
        project = make(options.draft.absolute(), options.project.absolute(), options.start, options.end, options.title, name)
    except ShortError as error:
        print(f"!! {error}")
        return 1
    print(f"Short pronto no CapCut: «{name}» ({project})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
