#!/usr/bin/env python3
"""Ajustes finais no rascunho do CapCut, para tudo ficar em trilhas separadas e editável com um clique.

- o overlay vira duas trilhas: `animacao` e `prints`;
- o avatar do pacote de marca é trocado pelo avatar animado do motor, sem parar durante a propaganda;
- foto e clipe parado ganham um zoom lento, como keyframe do CapCut;
- cada efeito sonoro vira um segmento próprio (e os `hit` ficam numa trilha só deles);
- as legendas entram numa trilha de texto nativa.
"""

import glob
import importlib
import json
import re
import shutil
import sys
import uuid
from copy import deepcopy
from pathlib import Path

import project
import promo
import sfx_mix

# Microssegundos por segundo: unidade de tempo do CapCut
MICROSECONDS = 1_000_000
# Duração do avatar em loop (ov/avatar_loop.mov)
AVATAR_LOOP = 10 * MICROSECONDS
# Ganho extra dos efeitos quando cada um é um segmento
SFX_GAIN = 0.5
# Marcador que o CapCut usa para a pasta do próprio rascunho
PLACEHOLDER = "##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##"


def new_id():
    """Identificador no formato do CapCut.

    Returns:
        str: O identificador.
    """
    return str(uuid.uuid4()).upper()


def find_track(tracks, name):
    """Trilha com esse nome; erro claro se o rascunho veio incompleto.

    Args:
        tracks (list): Trilhas do rascunho.
        name (str): Nome.

    Returns:
        dict: A trilha.
    """
    for track in tracks:
        if track.get("name") == name:
            return track
    raise project.ProjectError(f"rascunho sem a trilha '{name}'")


def empty_track(name, kind="video"):
    """Trilha vazia com nome próprio.

    Args:
        name (str): Nome.
        kind (str): Tipo.

    Returns:
        dict: A trilha.
    """
    return {"id": new_id(), "type": kind, "name": name, "segments": [], "flag": 0, "attribute": 0, "is_default_name": False}


def index_materials(materials):
    """Mapa id -> (tipo, material), para achar o material de um segmento.

    Args:
        materials (dict): Materiais do rascunho, por tipo.

    Returns:
        dict: Tipo e material por identificador.
    """
    return {item["id"]: (kind, item) for kind, items in materials.items() if isinstance(items, list) for item in items if isinstance(item, dict) and "id" in item}


def clone_segment(segment, material_id, start, duration, materials, by_id):
    """Copia um segmento-modelo apontando para outro material, com cópias próprias dos materiais auxiliares.

    Args:
        segment (dict): Segmento do rascunho.
        material_id (str): Identificador do material.
        start (int): Início, em microssegundos.
        duration (int): Duração, em microssegundos.
        materials (dict): Materiais do rascunho, por tipo.
        by_id (dict): Tipo e material por identificador.

    Returns:
        dict: O segmento.
    """
    clone = deepcopy(segment)
    references = []
    for reference in segment.get("extra_material_refs", []):
        kind, extra = by_id[reference]
        extra_clone = {**deepcopy(extra), "id": new_id()}
        materials[kind].append(extra_clone)
        references.append(extra_clone["id"])
    clone.update(
        id=new_id(),
        material_id=material_id,
        extra_material_refs=references,
        target_timerange={"start": start, "duration": duration},
        source_timerange={"start": 0, "duration": duration},
    )
    return clone


def split_overlay(tracks, windows):
    """Separa o overlay em trilha de animação e trilha de prints. Devolve um segmento-modelo de vídeo.

    Args:
        tracks (list): Trilhas do rascunho.
        windows (list): Janelas do overlay.

    Returns:
        dict: O segmento-modelo.
    """
    overlay = find_track(tracks, "overlay")
    if len(overlay["segments"]) != len(windows):
        raise project.ProjectError(f"o rascunho tem {len(overlay['segments'])} janelas e o plano tem {len(windows)}")
    model = deepcopy(overlay["segments"][0])
    drawn, pages = empty_track("animacao"), empty_track("prints")
    for segment, window in zip(overlay["segments"], windows):
        (pages if window["k"] == "P" else drawn)["segments"].append(segment)
    position = tracks.index(overlay)
    tracks[position : position + 1] = [track for track in (drawn, pages) if track["segments"]]
    return model


def replace_avatar(tracks, materials, by_id, model, stop, hidden=None):
    """Troca o avatar da marca pelo avatar do motor, em loop contínuo até `stop` (microssegundos).

    Args:
        tracks (list): Trilhas do rascunho.
        materials (dict): Materiais do rascunho, por tipo.
        by_id (dict): Tipo e material por identificador.
        model (dict): Modelo a copiar.
        stop (int): Fim, em microssegundos.
        hidden (Optional[tuple]): Começo e fim do trecho sem avatar (a propaganda), em microssegundos.
    """
    kind, base_material = by_id[model["material_id"]]
    folder = base_material["path"].rsplit("/", 1)[0]
    material = {**deepcopy(base_material), "id": new_id(), "duration": AVATAR_LOOP, "path": f"{folder}/avatar_loop.mov", "material_name": "avatar_loop.mov"}
    materials[kind].append(material)
    old = find_track(tracks, "avatar")
    track = empty_track("avatar")
    spans = [(0, stop)] if hidden is None else [(0, min(hidden[0], stop)), (hidden[1], stop)]
    for first, last in spans:
        for start in range(first, last, AVATAR_LOOP):
            segment = clone_segment(model, material["id"], start, min(AVATAR_LOOP, last - start), materials, by_id)
            segment["render_index"] = 3
            track["segments"].append(segment)
    tracks[tracks.index(old)] = track


def trim_overlaps(segments):
    """Encurta cada segmento que invade o seguinte: na mesma trilha o CapCut não aceita dois ao mesmo tempo.

    Args:
        segments (list): Segmentos de uma trilha.

    Returns:
        list: Os segmentos, em ordem de início.
    """
    ordered = sorted(segments, key=lambda segment: segment["target_timerange"]["start"])
    for current, following in zip(ordered, ordered[1:]):
        room = following["target_timerange"]["start"] - current["target_timerange"]["start"]
        if 0 < room < current["target_timerange"]["duration"]:
            current["target_timerange"]["duration"] = room
            if current.get("source_timerange"):
                current["source_timerange"]["duration"] = min(room, current["source_timerange"]["duration"])
    return ordered


def split_effects(tracks, materials, by_id, events, durations):
    """Troca o áudio contínuo de efeitos por um segmento por evento; os `hit` vão para `SFX hits`.

    Args:
        tracks (list): Trilhas do rascunho.
        materials (dict): Materiais do rascunho, por tipo.
        by_id (dict): Tipo e material por identificador.
        events (list): Efeitos, como pares (segundo, som).
        durations (dict): Duração de cada som.
    """
    effects = find_track(tracks, "SFX")
    model = deepcopy(effects["segments"][0])
    kind, base_material = by_id[model["material_id"]]
    folder = base_material["path"].rsplit("/", 1)[0]
    sounds = {}
    for name, duration in durations.items():
        sound = {**deepcopy(base_material), "id": new_id(), "duration": duration, "path": f"{folder}/sfx_{name}.wav"}
        for field in ("name", "material_name"):
            if field in sound:
                sound[field] = f"sfx_{name}.wav"
        materials[kind].append(sound)
        sounds[name] = sound
    common, hits = [], []
    for time, name in sorted(events):
        if name not in sounds:
            continue
        segment = clone_segment(model, sounds[name]["id"], int(time * MICROSECONDS), durations[name], materials, by_id)
        segment["volume"] = sfx_mix.VOLUMES[name] * SFX_GAIN
        (hits if name == "hit" else common).append(segment)
    effects["segments"] = trim_overlaps(common)
    if hits:
        hits_track = {**deepcopy(effects), "id": new_id(), "name": "SFX hits", "segments": trim_overlaps(hits)}
        tracks.insert(tracks.index(effects) + 1, hits_track)


def add_captions(tracks, materials, captions):
    """Coloca as trilhas de legenda logo abaixo da primeira trilha de áudio.

    Args:
        tracks (list): Trilhas do rascunho.
        materials (dict): Materiais do rascunho, por tipo.
        captions (dict): Legendas: trilhas e materiais.
    """
    for kind, items in captions["materials"].items():
        existing = {item["id"] for item in materials.setdefault(kind, [])}
        materials[kind] += [item for item in items if item["id"] not in existing]
    first_audio = next(index for index, track in enumerate(tracks) if track["type"] == "audio")
    known = {track["id"] for track in tracks}
    tracks[first_audio:first_audio] = [track for track in captions["tracks"] if track["id"] not in known]


def shift_captions(captions, cut):
    """Devolve uma cópia das legendas com os tempos já deslocados pela propaganda.

    Args:
        captions (dict): Legendas: trilhas e materiais.
        cut (PromoCut): Corte da propaganda.

    Returns:
        dict: As legendas deslocadas.
    """
    shifted = deepcopy(captions)
    for track in shifted["tracks"]:
        for segment in track["segments"]:
            span = segment["target_timerange"]
            if cut.exists and span["start"] >= cut.resume * MICROSECONDS - 1000:
                span["start"] += int(cut.shift * MICROSECONDS)
    return shifted


def still_segments(tracks, by_id, still_clips):
    """Segmentos de B-roll em que a imagem fica parada: fotos e os clipes marcados como parados.

    Print de página não entra: a própria cena já aproxima do trecho marcado.

    Args:
        tracks (list): Trilhas do rascunho.
        by_id (dict): Tipo e material por identificador.
        still_clips (list): Pares (arquivo, começo na fonte em segundos) dos clipes parados.

    Returns:
        list: Os segmentos.
    """
    found = []
    for track in tracks:
        if track.get("name") != "clips":
            continue
        for segment in track["segments"]:
            material = by_id[segment["material_id"]][1]
            name, start = Path(material.get("path") or "").name, segment["source_timerange"]["start"] / MICROSECONDS
            listed = any(name == file and abs(start - second) < 0.1 for file, second in still_clips)
            if material.get("type") == "photo" or listed:
                found.append(segment)
    return found


def transform(draft, windows, events, durations, captions, hidden_avatar=None, show_avatar=True, zoom=0.0, still_clips=()):
    """Aplica todos os ajustes ao JSON de um rascunho (altera e devolve o próprio dicionário).

    Args:
        draft (dict): JSON do rascunho.
        windows (list): Janelas do overlay.
        events (list): Efeitos, como pares (segundo, som).
        durations (dict): Duração de cada som.
        captions (dict): Legendas: trilhas e materiais.
        hidden_avatar (Optional[tuple]): Trecho sem avatar, em microssegundos.
        show_avatar (bool): False se o avatar está desligado no config.json.
        zoom (float): Quanto a imagem parada cresce; 0 desliga.
        still_clips (list): Clipes parados, como pares (arquivo, segundo da fonte).

    Returns:
        dict: O próprio rascunho.
    """
    materials, tracks = draft["materials"], draft["tracks"]
    by_id = index_materials(materials)
    ending = video_end(tracks)
    model = split_overlay(tracks, windows)
    if zoom:
        for segment in still_segments(tracks, by_id, still_clips):
            capcut_module("keyframes").add_zoom(segment, zoom)
    if show_avatar:
        # Sem o pacote de marca o rascunho vem sem essa trilha; o avatar do motor não depende dele
        if not any(track.get("name") == "avatar" for track in tracks):
            tracks.insert(tracks.index(find_track(tracks, "narration")), empty_track("avatar"))
        replace_avatar(tracks, materials, by_id, model, ending, hidden_avatar)
    split_effects(tracks, materials, by_id, events, durations)
    add_captions(tracks, materials, captions)
    return draft


def video_end(tracks):
    """Onde o avatar sai: no começo da vinheta final ou, sem ela, no fim do vídeo.

    Args:
        tracks (list): Trilhas do rascunho.

    Returns:
        int: Instante em microssegundos.
    """
    if any(track.get("name") == "final" for track in tracks):
        return find_track(tracks, "final")["segments"][0]["target_timerange"]["start"]
    last = find_track(tracks, "filler")["segments"][-1]["target_timerange"]
    return last["start"] + last["duration"]


def draft_files(draft_dir):
    """Os JSONs que guardam a linha do tempo: o CapCut mantém cópias, e todas têm que ficar iguais.

    Args:
        draft_dir (Path): Pasta do rascunho.

    Returns:
        list: Os arquivos.
    """
    return [draft_dir / "draft_info.json", draft_dir / "draft_content.json", *map(Path, glob.glob(str(draft_dir / "Timelines" / "*" / "draft_info.json")))]


def missing_media(draft_dir):
    """Gate de mídia: arquivos citados no rascunho que não existem (o CapCut abriria "mídia não encontrada").

    Args:
        draft_dir (Path): Pasta do rascunho.

    Returns:
        list: Os arquivos.
    """
    missing = set()
    for path in draft_files(draft_dir):
        for reference in re.findall(r'"path":"([^"]+)"', path.read_text(encoding="utf8")):
            inside_draft = PLACEHOLDER in reference
            real = reference.replace(PLACEHOLDER, str(draft_dir))
            # Recursos do próprio aplicativo não são responsabilidade nossa
            application = real.startswith("/Applications") or "/Resources/" in real or "com.lveditor" in real.split("/media/")[0]
            if (inside_draft or (real.startswith("/") and not application)) and not Path(real).exists():
                missing.add(real)
    return sorted(missing)


def capcut_module(name):
    """Módulo de scripts/capcut, que mora na skill.

    Args:
        name (str): Nome do módulo.

    Returns:
        module: O módulo.
    """
    folder = str(project.skill_root() / "scripts" / "capcut")
    if folder not in sys.path:
        sys.path.insert(0, folder)
    return importlib.import_module(name)


def accepted_still_clips():
    """Clipes do plano que ficam parados de propósito (STATIC_OK no blocks.py).

    Returns:
        list: Pares (arquivo, segundo da fonte).
    """
    import blocks
    import gate_static_clips

    allowed = getattr(blocks, "STATIC_OK", {})
    clips = project.read_json(project.ANIMATION_DIR / "plan.json")["clips"] if allowed else []
    return [(project.find_source(blocks.SRC[clip["src"]]).name, clip["in"]) for clip in clips if gate_static_clips.is_accepted(clip, allowed)]


def load_captions():
    """Legendas do usuário, se houver; senão as nativas geradas da transcrição (ou nenhuma, se desligadas).

    Returns:
        dict: Trilhas e materiais.
    """
    native_captions = capcut_module("native_captions")
    own = project.read_json(project.ANIMATION_DIR / "legendas_usuario.json")
    if own:
        return own
    if project.channel_config()["montagem"]["legendas"]["usar"]:
        return native_captions.build(str(project.ANIMATION_DIR / "transcription.json"))
    return {"tracks": [], "materials": {}}


def all_events(cut, piece):
    """Efeitos do vídeo e da propaganda, já no tempo final.

    Args:
        cut (PromoCut): Corte da propaganda.
        piece (Optional[str]): Peça do patrocinador.

    Returns:
        list: Pares (segundo, som).
    """
    scene = project.read_json(project.ANIMATION_DIR / "ev.json")
    events = sfx_mix.placed_events(scene["ev"], cut)
    if cut.exists:
        promo_events = project.read_json(project.promo_files(piece)["events"])["ev"]
        events += [(cut.stop + time, sound) for time, sound in promo_events]
    return events


def main():
    """Ajusta todas as cópias do rascunho e confere a mídia.

    Returns:
        int: 1 se faltar mídia.
    """
    config = project.load_config()
    cut = promo.project_cut()
    draft_dir = project.capcut_drafts_dir() / config["nome"]
    media_dir = draft_dir / "media"
    durations = {}
    for name in sfx_mix.VOLUMES:
        source = sfx_mix.SOUNDS_DIR / f"{name}.wav"
        shutil.copyfile(source, media_dir / f"sfx_{name}.wav")
        durations[name] = int(project.media_duration(source) * MICROSECONDS)
    preferences = project.channel_config()
    show_avatar = preferences["visual"]["avatar"]["mostrar"]
    if show_avatar:
        shutil.copyfile(project.ANIMATION_DIR / "ov" / "avatar_loop.mov", media_dir / "avatar_loop.mov")
    # Com avatar_visivel desligado, ele some enquanto a propaganda passa
    hides = cut.exists and not preferences["montagem"]["propaganda"]["avatar_visivel"]
    hidden = tuple(int(time * MICROSECONDS) for time in (cut.stop, cut.stop + cut.duration)) if hides else None
    windows = project.read_json(project.ANIMATION_DIR / "plan.json")["windows"]
    captions = shift_captions(load_captions(), cut)
    for track in captions["tracks"]:
        track["segments"] = trim_overlaps(track["segments"])
    events = all_events(cut, config.get("promo"))
    gentle = preferences["montagem"]["zoom_suave"]
    zoom, still_clips = (gentle["intensidade"], accepted_still_clips()) if gentle["usar"] else (0.0, [])
    files = draft_files(draft_dir)
    # Uma vez só: as cópias da linha do tempo saem idênticas, inclusive os identificadores
    draft = transform(project.read_json(files[0]), windows, events, durations, captions, hidden, show_avatar, zoom, still_clips)
    for path in files:
        path.write_text(json.dumps(draft, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    # Como o rascunho saiu daqui: é com isto que learn_from_edits.py compara o que o usuário mudou
    project.write_json(project.ANIMATION_DIR / "rascunho_original.json", draft)
    print("trilhas:", ", ".join(f"{track.get('name') or track['type']} ({len(track['segments'])})" for track in draft["tracks"]))
    missing = missing_media(draft_dir)
    print("GATE MÍDIA:", f"faltam {len(missing)}: {missing[:5]}" if missing else "ok")
    return 1 if missing else 0


if __name__ == "__main__":
    project.run_cli(main)
