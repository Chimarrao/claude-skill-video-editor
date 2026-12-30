#!/usr/bin/env python3
"""Gate do rascunho: relê o projeto do CapCut recém-montado e confere se ele é o que foi planejado.

    CÓPIAS      as cópias da linha do tempo que o CapCut mantém são iguais
    TRILHA      nenhum segmento em cima de outro na mesma trilha
    CLIPE       cada B-roll e cada janela de animação está no tempo certo, com o trecho e a velocidade certos
    AVATAR      presente do começo até a vinheta final, inclusive durante a propaganda (conforme o config.json)
    TRANSIÇÃO   as planejadas estão lá, cada uma com o corte no meio, e nenhuma a mais
    LEGENDA     toda palavra dita tem legenda
    ZOOM        nenhuma gravação se aproxima sozinha: só foto pode

Roda logo depois da montagem. Não serve para rascunho que o usuário já editou: ali a diferença é de propósito.

Uso: gate_draft.py [--file draft_content.json]      --file confere só uma cópia da linha do tempo
"""

import sys
from pathlib import Path

import anchors
import postprocess_draft
import project
import promo
import transitions

# Microssegundos por segundo, a unidade do CapCut
MICROSECONDS = 1_000_000
# Diferença de tempo aceita, em segundos: um quadro a 30 fps, porque o editor arredonda para o quadro
FRAME = 0.034
# Diferença de velocidade aceita
SPEED_TOLERANCE = 0.01
# Sobreposição aceita na mesma trilha, em segundos: só arredondamento
MAX_OVERLAP = 0.001
# Folga em volta da legenda e parte das palavras que pode ficar sem ela (respiros e palavras muito curtas)
CAPTION_MARGIN, MAX_UNCAPTIONED = 0.3, 0.02
# Problemas mostrados, para o relatório não virar uma parede
MAX_SHOWN = 20


def read_tracks(draft):
    """Linha do tempo em formato simples.

    Args:
        draft (dict): JSON do rascunho.

    Returns:
        list: Uma trilha por item: nome, tipo e segmentos (arquivo, início, fim, entrada na fonte e velocidade, em segundos).
    """
    materials = {item["id"]: item for items in draft["materials"].values() if isinstance(items, list) for item in items if isinstance(item, dict) and "id" in item}
    tracks = []
    for track in draft["tracks"]:
        segments = []
        for segment in track["segments"]:
            span, source = segment["target_timerange"], segment.get("source_timerange") or {}
            segments.append({
                "file": (materials.get(segment["material_id"], {}).get("path") or "").rsplit("/", 1)[-1],
                "start": span["start"] / MICROSECONDS,
                "end": (span["start"] + span["duration"]) / MICROSECONDS,
                "in": source.get("start", 0) / MICROSECONDS,
                "speed": segment.get("speed") or 1.0,
            })
        tracks.append({"name": track.get("name") or track["type"], "type": track["type"], "segments": sorted(segments, key=lambda item: item["start"])})
    return tracks


def segments_of(tracks, *names):
    """Segmentos de uma ou mais trilhas.

    Args:
        tracks (list): O resultado de read_tracks.
        *names (str): Nomes das trilhas.

    Returns:
        list: Os segmentos.
    """
    return [segment for track in tracks if track["name"] in names for segment in track["segments"]]


def overlap_problems(tracks):
    """Segmentos em cima de outros na mesma trilha.

    Args:
        tracks (list): O resultado de read_tracks.

    Returns:
        list: Problemas em texto.
    """
    return [
        f"TRILHA {track['name']}: {before['file'] or 'segmento'} invade o seguinte em {after['start']:.2f}s"
        for track in tracks
        for before, after in zip(track["segments"], track["segments"][1:])
        if before["end"] - after["start"] > MAX_OVERLAP
    ]


def clip_problems(tracks, spec, cut):
    """B-roll e janelas fora do lugar.

    Args:
        tracks (list): O resultado de read_tracks.
        spec (dict): Conteúdo do capcut_spec.json, nos tempos do áudio original.
        cut (PromoCut): Corte da propaganda.

    Returns:
        list: Problemas em texto.
    """
    shift = lambda time: time + (cut.shift if cut.exists and time >= cut.resume - 0.001 else 0)
    problems = []
    placed = segments_of(tracks, "clips")
    for clip in spec["clips"]:
        name, start = Path(clip["file"]).name, shift(clip["t_start"])
        found = [segment for segment in placed if segment["file"] == name and abs(segment["start"] - start) <= FRAME]
        if not found:
            problems.append(f"CLIPE {clip['item']}: {name[:40]} não está em {start:.2f}s")
        elif abs(found[0]["in"] - clip["in"]) > FRAME * clip["speed"] or abs(found[0]["speed"] - clip["speed"]) > SPEED_TOLERANCE:
            problems.append(f"CLIPE {clip['item']}: em {start:.2f}s com outro trecho ou velocidade ({found[0]['in']:.2f}s a {found[0]['speed']:.2f}x)")
    windows = segments_of(tracks, "animacao", "prints")
    for part in spec["overlay_parts"]:
        name, start = Path(part["file"]).name, shift(part["start"])
        if not any(segment["file"] == name and abs(segment["start"] - start) <= FRAME for segment in windows):
            problems.append(f"CLIPE animação {name} não está em {start:.2f}s")
    return problems


def avatar_problems(tracks, preferences, cut, has_ending=True):
    """Buracos na trilha do avatar.

    Args:
        tracks (list): O resultado de read_tracks.
        preferences (dict): Conteúdo do config.json.
        cut (PromoCut): Corte da propaganda.
        has_ending (bool): True se o vídeo deve ter vinheta final.

    Returns:
        list: Problemas em texto.
    """
    if not preferences["visual"]["avatar"]["mostrar"]:
        return ["AVATAR: aparece, mas está desligado no config.json"] if segments_of(tracks, "avatar") else []
    ending = min((segment["start"] for segment in segments_of(tracks, "final")), default=None)
    if ending is None:
        if has_ending:
            return ["AVATAR: o rascunho não tem a vinheta final"]
        ending = max((segment["end"] for segment in segments_of(tracks, "filler")), default=0.0)
    # Trecho em que ele pode faltar: a propaganda, se o config.json pedir
    absent = (cut.stop, cut.stop + cut.duration) if cut.exists and not preferences["montagem"]["propaganda"]["avatar_visivel"] else None
    problems, covered = [], 0.0
    for segment in segments_of(tracks, "avatar"):
        planned = absent and abs(covered - absent[0]) <= FRAME and abs(segment["start"] - absent[1]) <= FRAME
        if segment["start"] - covered > FRAME and not planned:
            problems.append(f"AVATAR: some de {covered:.2f}s a {segment['start']:.2f}s")
        covered = max(covered, segment["end"])
    if ending - covered > FRAME:
        problems.append(f"AVATAR: some de {covered:.2f}s até a vinheta final, em {ending:.2f}s")
    return problems


def transition_problems(tracks, items, fps):
    """Transições fora do lugar, faltando ou sobrando.

    Args:
        tracks (list): O resultado de read_tracks.
        items (list): As transições planejadas.
        fps (float): Quadros por segundo.

    Returns:
        list: Problemas em texto.
    """
    placed = segments_of(tracks, transitions.TRACK)
    problems = [f"TRANSIÇÃO: o rascunho tem {len(placed)} e o plano tem {len(items)}"] if len(placed) != len(items) else []
    for item in items:
        start = transitions.frame_span(item, fps)[0] / fps
        if not any(abs(segment["start"] - start) <= FRAME and f"_{item['kind']}_" in segment["file"] for segment in placed):
            problems.append(f"TRANSIÇÃO: falta {item['kind']} em {item['t']:.2f}s ({item['use']})")
    return problems


def planned_transitions(cut):
    """Transições que o rascunho deveria ter.

    Args:
        cut (PromoCut): Corte da propaganda.

    Returns:
        list: As transições; vazia se estão desligadas no config.json.
    """
    import blocks

    options = project.channel_config()["montagem"]["transicoes"]
    if not options["usar"]:
        return []
    times, _ = anchors.resolve_times(anchors.load_anchors(), anchors.load_words())
    return transitions.plan_transitions(project.read_json(project.ANIMATION_DIR / "plan.json"), getattr(blocks, "TRANSITIONS", []), times, cut, options)[0]


def zoom_problems(draft):
    """Gravações com aproximação lenta: o usuário só aceita isso em foto.

    Args:
        draft (dict): JSON do rascunho.

    Returns:
        list: Problemas em texto.
    """
    videos = {item["id"]: item for item in draft["materials"].get("videos", [])}
    return [
        f"ZOOM: {Path(videos[segment['material_id']].get('path') or '').name[:40]} em {segment['target_timerange']['start'] / MICROSECONDS:.2f}s"
        for track in draft["tracks"]
        for segment in track["segments"]
        if segment.get("common_keyframes") and segment["material_id"] in videos and videos[segment["material_id"]].get("type") != "photo"
    ]


def caption_problems(tracks, words, cut):
    """Palavras ditas sem legenda na tela.

    Args:
        tracks (list): O resultado de read_tracks.
        words (list): Palavras da transcrição.
        cut (PromoCut): Corte da propaganda.

    Returns:
        list: Problemas em texto.
    """
    captions = [segment for track in tracks if track["type"] == "text" for segment in track["segments"]]
    # O que foi dito dentro do corte não vai para o vídeo
    spoken = [cut.to_final((word["s"] + word["e"]) / 2) for word in words if not (cut.exists and cut.stop < word["s"] < cut.resume)]
    bare = [time for time in spoken if not any(item["start"] - CAPTION_MARGIN <= time <= item["end"] + CAPTION_MARGIN for item in captions)]
    if len(bare) > MAX_UNCAPTIONED * len(spoken):
        return [f"LEGENDA: {len(bare)} de {len(spoken)} palavras sem legenda, a primeira em {bare[0]:.1f}s e a última em {bare[-1]:.1f}s"]
    return []


def check_draft(draft, spec, words, cut):
    """Confere uma cópia da linha do tempo.

    Args:
        draft (dict): JSON do rascunho.
        spec (dict): Conteúdo do capcut_spec.json.
        words (Optional[list]): Palavras da transcrição, ou None se as legendas estão desligadas.
        cut (PromoCut): Corte da propaganda.

    Returns:
        list: Problemas em texto.
    """
    tracks = read_tracks(draft)
    problems = overlap_problems(tracks) + clip_problems(tracks, spec, cut) + avatar_problems(tracks, project.channel_config(), cut, project.ending_seconds() > 0) + zoom_problems(draft)
    return problems + (caption_problems(tracks, words, cut) if words else [])


def main():
    """Confere o rascunho do projeto.

    Returns:
        int: 1 se houver problema.
    """
    if "--file" in sys.argv:
        files = [Path(sys.argv[sys.argv.index("--file") + 1])]
    else:
        files = postprocess_draft.draft_files(project.capcut_drafts_dir() / project.load_config()["nome"])
    drafts = [project.read_json(path) for path in files]
    spec, cut = project.read_json(project.ANIMATION_DIR / "capcut_spec.json"), promo.project_cut()
    words = anchors.load_words() if postprocess_draft.load_captions()["tracks"] else None
    problems = check_draft(drafts[0], spec, words, cut)
    timeline = read_tracks(drafts[0])
    problems += transition_problems(timeline, planned_transitions(cut), drafts[0].get("fps") or 30.0)
    problems += [f"CÓPIAS: {path.parent.name}/{path.name} é diferente da principal" for path, draft in zip(files[1:], drafts[1:]) if read_tracks(draft) != timeline]
    for problem in problems[:MAX_SHOWN]:
        print("  !!", problem)
    print(f"GATE RASCUNHO: {len(problems)} problema(s)" if problems else f"GATE RASCUNHO: ok ({sum(len(track['segments']) for track in timeline)} segmentos)")
    return 1 if problems else 0


if __name__ == "__main__":
    project.run_cli(main)
