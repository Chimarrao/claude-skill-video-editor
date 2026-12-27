#!/usr/bin/env python3
"""Troca um pedaço de um rascunho já editado, sem remontar o projeto: cortes, volumes, posições e tudo que o usuário mexeu ficam como estão.

O pedaço novo entra no lugar do antigo, com o mesmo começo, a mesma duração, o mesmo tamanho e os mesmos efeitos.

Uso (com o CapCut FECHADO):
  replace_piece.py <rascunho> --list [trilha]                          mostra os pedaços numerados de cada trilha
  replace_piece.py <rascunho> --track clips --at 83.5 --file novo.mp4 --in 12 [--speed 2]
  replace_piece.py <rascunho> --track animacao --number 7 --file ov/w006.mov
  replace_piece.py <rascunho> --undo                                   desfaz a última troca
  --dry-run        mostra o que faria, sem gravar
  --backups PASTA  onde guardar as cópias (padrão: .trocas_<rascunho>, ao lado da pasta dele)

--in é o segundo do arquivo novo em que o trecho começa. Sem --speed, vale a velocidade que o pedaço já tem.
Saída: 0 = feito · 1 = recusado, e nada mudou.
"""

import argparse
import shutil
import sys
from copy import deepcopy
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import draft_edit  # noqa: E402
from draft_format import MICROSECONDS, PLACEHOLDER, cover_scale, index_materials, new_id, probe_video, to_us  # noqa: E402

# Falta aceita no fim do arquivo novo, em segundos (arredondamento de quadro)
END_TOLERANCE = 0.04
# Campos do segmento que a troca pode mudar
CHANGED_FIELDS = ("material_id", "source_timerange", "speed", "clip")


def find_track(draft, name):
    """Trilha pelo nome.

    Args:
        draft (dict): JSON do rascunho.
        name (str): Nome da trilha.

    Returns:
        dict: A trilha.
    """
    tracks = [track for track in draft["tracks"] if track["type"] == "video" and track.get("name") == name]
    if len(tracks) != 1:
        names = ", ".join(track.get("name") or "(sem nome)" for track in draft["tracks"] if track["type"] == "video")
        raise draft_edit.EditError(f"trilha de vídeo '{name}' não encontrada (há: {names})")
    return tracks[0]


def ordered(track):
    """Segmentos em ordem de tempo.

    Args:
        track (dict): A trilha.

    Returns:
        list: Os segmentos.
    """
    return sorted(track["segments"], key=lambda segment: segment["target_timerange"]["start"])


def pick_segment(track, number=None, moment=None):
    """Segmento pelo número da listagem ou pelo instante do vídeo.

    Args:
        track (dict): A trilha.
        number (Optional[int]): Número, a partir de 1.
        moment (Optional[float]): Instante, em segundos.

    Returns:
        dict: O segmento.
    """
    segments = ordered(track)
    if number is not None:
        if not 1 <= number <= len(segments):
            raise draft_edit.EditError(f"a trilha tem {len(segments)} pedaços; o {number} não existe")
        return segments[number - 1]
    time = to_us(moment)
    found = [segment for segment in segments if segment["target_timerange"]["start"] <= time < segment["target_timerange"]["start"] + segment["target_timerange"]["duration"]]
    if not found:
        raise draft_edit.EditError(f"não há pedaço nessa trilha em {moment:.2f}s")
    return found[0]


def list_pieces(draft, only=None):
    """Linhas com os pedaços de cada trilha de vídeo.

    Args:
        draft (dict): JSON do rascunho.
        only (Optional[str]): Mostra só esta trilha.

    Returns:
        list: As linhas.
    """
    materials, lines = index_materials(draft["materials"]), []
    for track in draft["tracks"]:
        if track["type"] != "video" or (only and track.get("name") != only):
            continue
        lines.append(f"trilha {track.get('name') or '(sem nome)'}")
        for number, segment in enumerate(ordered(track), start=1):
            span, source = segment["target_timerange"], segment.get("source_timerange") or {"start": 0}
            material = materials.get(segment["material_id"], ("", {}))[1]
            name = (material.get("path") or material.get("material_name") or "?").rsplit("/", 1)[-1]
            lines.append(f"  {number:3d}  {span['start'] / MICROSECONDS:8.2f}s  {span['duration'] / MICROSECONDS:6.2f}s  fonte {source['start'] / MICROSECONDS:8.2f}s  {segment.get('speed') or 1:g}x  {name[:70]}")
    return lines


def free_name(media, source):
    """Nome para o arquivo novo em media/, sem passar por cima de outro.

    Args:
        media (Path): Pasta media/ do rascunho.
        source (Path): O arquivo novo.

    Returns:
        str: O nome.
    """
    name, count = source.name, 2
    while (media / name).exists():
        name, count = f"{source.stem}_{count}{source.suffix}", count + 1
    return name


def replace(editor, segment, source, start, speed=None):
    """Aponta o segmento para outro trecho de vídeo. Só altera o rascunho em memória.

    Args:
        editor (draft_edit.DraftEditor): O rascunho aberto.
        segment (dict): O segmento a trocar.
        source (Path): O arquivo novo.
        start (float): Começo do trecho no arquivo, em segundos.
        speed (Optional[float]): Velocidade nova; None mantém a atual.

    Returns:
        str: Nome do arquivo dentro de media/.
    """
    draft = editor.draft
    materials = index_materials(draft["materials"])
    kind, old = materials[segment["material_id"]]
    if kind != "videos" or any(materials.get(reference, ("",))[0] == "drafts" for reference in segment.get("extra_material_refs", [])):
        raise draft_edit.EditError("esse pedaço é uma composição do CapCut (vinheta, por exemplo); troque por lá")
    seconds, width, height = probe_video(source)
    new_speed = float(speed or segment.get("speed") or 1)
    needed = segment["target_timerange"]["duration"] / MICROSECONDS * new_speed
    if start < 0 or start + needed > seconds + END_TOLERANCE:
        raise draft_edit.EditError(f"o arquivo novo tem {seconds:.2f}s e o trecho pede de {start:.2f}s a {start + needed:.2f}s")
    name = free_name(editor.draft_dir / "media", source)
    # O caminho segue o jeito do material antigo: marcador do CapCut ou pasta absoluta
    folder = old["path"].rsplit("/", 1)[0] if "/media/" in (old.get("path") or "") else f"{PLACEHOLDER}/media"
    material = {**deepcopy(old), "id": new_id(), "path": f"{folder}/{name}", "material_name": name, "width": width, "height": height, "duration": to_us(seconds), "type": "video", "has_audio": False}
    if "local_material_id" in material:
        # Ligava o material ao arquivo antigo na lista de mídia do projeto
        material["local_material_id"] = ""
    draft["materials"]["videos"].append(material)
    segment["material_id"] = material["id"]
    segment["source_timerange"] = {**(segment.get("source_timerange") or {}), "start": to_us(start), "duration": round(segment["target_timerange"]["duration"] * new_speed)}
    # A escala que só servia para cobrir a tela com o arquivo antigo é refeita para o novo; zoom dado pelo usuário é mantido por cima
    before, after = cover_scale(old.get("width") or width, old.get("height") or height), cover_scale(width, height)
    if before != after and not segment.get("common_keyframes"):
        scale = segment["clip"]["scale"]
        segment["clip"] = {**segment["clip"], "scale": {axis: round(scale[axis] / before * after, 4) for axis in scale}}
    if new_speed != segment.get("speed"):
        segment["speed"] = new_speed
        for reference in segment.get("extra_material_refs", []):
            group, extra = materials.get(reference, ("", None))
            if group == "speeds":
                extra["speed"] = new_speed
    return name


def main(arguments=None):
    """Lista, troca ou desfaz.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        int: 1 se a troca foi recusada.
    """
    parser = argparse.ArgumentParser(description="Troca um pedaço de um rascunho do CapCut já editado")
    parser.add_argument("draft", type=Path)
    parser.add_argument("--list", nargs="?", const="", metavar="TRILHA")
    parser.add_argument("--track", default="clips")
    parser.add_argument("--number", type=int)
    parser.add_argument("--at", type=float)
    parser.add_argument("--file", type=Path)
    parser.add_argument("--in", dest="start", type=float, default=0.0)
    parser.add_argument("--speed", type=float)
    parser.add_argument("--undo", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--backups", type=Path)
    options = parser.parse_args(arguments)
    options.draft = options.draft.absolute()
    backups = options.backups or options.draft.with_name(f".trocas_{options.draft.name}")
    try:
        editor = draft_edit.DraftEditor(options.draft, backups)
        if options.list is not None:
            print("\n".join(list_pieces(editor.draft, options.list)))
            return 0
        if not options.dry_run:
            editor.check_closed()
        if options.undo:
            print(f"desfeita a troca de {draft_edit.undo(options.draft, backups)}")
            return 0
        if options.file is None or (options.number is None) == (options.at is None):
            parser.error("informe --file e um dos dois: --number ou --at")
        if not options.file.is_file():
            raise draft_edit.EditError(f"arquivo não encontrado: {options.file}")
        segment = pick_segment(find_track(editor.draft, options.track), options.number, options.at)
        speeds = [reference for reference in segment.get("extra_material_refs", []) if index_materials(editor.draft["materials"]).get(reference, ("",))[0] == "speeds"]
        name = replace(editor, segment, options.file, options.start, options.speed)
        editor.verify({segment["id"]: CHANGED_FIELDS}, tuple(speeds))
        span = segment["target_timerange"]
        where = f"{span['start'] / MICROSECONDS:.2f}s, por {span['duration'] / MICROSECONDS:.2f}s"
        if options.dry_run:
            print(f"trocaria o pedaço em {where} por {name}; nada mais mudaria")
            return 0
        shutil.copy2(options.file, options.draft / "media" / name)
        saved = editor.save()
    except draft_edit.EditError as error:
        print(f"!! {error}")
        return 1
    print(f"trocado: {options.track} em {where} agora é {name}. Cópia do que era: {saved}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
