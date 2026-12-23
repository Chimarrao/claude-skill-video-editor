#!/usr/bin/env python3
"""Compara o rascunho do CapCut editado pelo usuário com o que a skill gerou, para aprender o gosto dele. Só lê; nunca altera o rascunho.

Uso:  python analyze_user_edits.py <pasta do rascunho ou draft_info.json> [--spec capcut_spec.json] [--md saida.md] [--json saida.json]

Mostra animações cortadas ou ampliadas, clipes esticados ou trocados, e logos, vídeos e faixas que ele acrescentou.
Os tempos saem na linha do tempo original do plano, descontando o que ele inseriu. O CapCut regrava os arquivos: analise uma cópia.
"""

import argparse
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

# Microssegundos em um segundo
MICROSECONDS = 1e6
# Extensões de foto
PHOTO_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".svg")
# Diferença, em segundos, para reconhecer o mesmo trecho e a mesma duração de um clipe planejado
SAME_SOURCE, SAME_DURATION = 0.6, 0.3
# Diferença de velocidade que não conta como mudança
SAME_SPEED = 0.05
# Escala da animação que conta como zoom manual
MIN_ZOOM_CHANGE = 0.02
# Vão entre trechos da narração que conta como inserção, e vão na animação que conta como corte
MIN_INSERTION, MIN_REMOVAL = 0.5, 0.3


@dataclass
class Segment:
    """Um pedaço de mídia na linha do tempo do rascunho. Tempos em segundos."""

    track: str
    kind: str
    file: str
    is_photo: bool
    start: float
    end: float
    source: tuple
    speed: float
    scale: float
    position: tuple

    @property
    def duration(self):
        """Duração na tela.

        Returns:
            float: Segundos.
        """
        return self.end - self.start


def file_name(material):
    """Nome do arquivo de um material, ou o nome que o CapCut deu.

    Args:
        material (dict): Material do rascunho.

    Returns:
        str: O nome.
    """
    return os.path.basename((material.get("path") or "").replace("\\", "/")) or material.get("material_name") or material.get("name") or "?"


def seconds(time_range):
    """(início, fim) em segundos de um intervalo do CapCut.

    Args:
        time_range (Optional[dict]): Intervalo do CapCut.

    Returns:
        tuple: Início e fim.
    """
    start = (time_range or {}).get("start", 0)
    return start / MICROSECONDS, (start + (time_range or {}).get("duration", 0)) / MICROSECONDS


def read_tracks(draft):
    """Faixas do rascunho: [(nome, tipo, [Segment])].

    Args:
        draft (dict): JSON do rascunho.

    Returns:
        list: As trilhas.
    """
    materials = {material["id"]: material for kind in ("videos", "audios") for material in draft["materials"].get(kind, [])}
    tracks = []
    for track in draft["tracks"]:
        name, segments = track.get("name") or "", []
        for raw in track["segments"]:
            material, clip = materials.get(raw["material_id"], {}), raw.get("clip") or {}
            file, transform = file_name(material), clip.get("transform") or {}
            start, end = seconds(raw["target_timerange"])
            segments.append(Segment(
                name, track["type"], file, material.get("type") == "photo" or file.lower().endswith(PHOTO_EXTENSIONS), start, end,
                seconds(raw.get("source_timerange")), raw.get("speed") or 1, (clip.get("scale") or {}).get("x") or 1, (transform.get("x", 0), transform.get("y", 0)),
            ))
        tracks.append((name, track["type"], segments))
    return tracks


# ---------- tempo original ----------
class NarrationClock:
    """Converte o tempo do rascunho editado para o tempo original, seguindo os trechos da narração."""

    def __init__(self, tracks):
        """Guarda (início, fim, início na fonte) de cada trecho da narração.

        Args:
            tracks (list): Trilhas do rascunho.
        """
        self.pieces = sorted(
            (segment.start, segment.end, segment.source[0]) for _, kind, segments in tracks if kind == "audio" for segment in segments if "voice_narration" in segment.file
        )

    def original(self, moment):
        """Tempo original, ou None quando o instante cai numa inserção do usuário.

        Args:
            moment (float): Instante, em segundos.

        Returns:
            Optional[float]: O tempo na narração, ou None.
        """
        for start, end, source in self.pieces:
            if start - 1e-3 <= moment <= end + 1e-3:
                return round(source + moment - start, 3)
        return None

    def insertions(self):
        """Pontos em que o usuário abriu espaço ou pulou narração.

        Returns:
            list: Os pontos, com a duração de cada um.
        """
        found = []
        for (start, end, source), (next_start, _, next_source) in zip(self.pieces, self.pieces[1:]):
            if next_start - end > MIN_INSERTION or abs((next_start - next_source) - (start - source)) > MIN_INSERTION:
                found.append({"in_user_time": [round(end, 2), round(next_start, 2)], "duration": round(next_start - end, 2), "narration_skipped": round(next_source - (source + end - start), 2)})
        return found


# ---------- comparação ----------
@dataclass
class Comparison:
    """O que mudou entre o plano e o rascunho editado."""

    insertions: list = field(default_factory=list)
    clips: list = field(default_factory=list)
    logos_photos: list = field(default_factory=list)
    overlay_kept: list = field(default_factory=list)
    overlay_removed: list = field(default_factory=list)
    overlay_zoom: list = field(default_factory=list)
    tracks_extras: list = field(default_factory=list)
    videos_new: list = field(default_factory=list)


def rounded(values, digits=2):
    """Lista arredondada.

    Args:
        values (list): Valores.
        digits (int): Casas decimais.

    Returns:
        list: Os valores arredondados.
    """
    return [round(value, digits) for value in values]


def planned_duration(clip):
    """Duração do clipe no plano.

    Args:
        clip (dict): Clipe do plano.

    Returns:
        float: Segundos.
    """
    return (clip["out"] - clip["in"]) / clip["speed"]


def compare_clip(segment, original, planned):
    """Diferença entre um clipe do rascunho e os planejados da mesma fonte.

    Args:
        segment (Segment): Clipe do rascunho.
        original (Optional[float]): Tempo na narração.
        planned (list): O que o plano previa.

    Returns:
        dict: O que mudou.
    """
    match = next((clip for clip in planned if abs(clip["in"] - segment.source[0]) < SAME_SOURCE), None)
    row = {"file": segment.file, "time_original": [original, round(original + segment.duration, 2)], "source": rounded(segment.source), "speed": round(segment.speed, 2), "planned": None, "change": "TROCA DE TRECHO/NOVO"}
    if match:
        length = planned_duration(match)
        same = abs(segment.duration - length) < SAME_DURATION and abs(segment.speed - match["speed"]) < SAME_SPEED
        row["planned"] = {"t": rounded((match["t_start"], match["t_start"] + length), 1), "speed": match["speed"]}
        row["change"] = "equal" if same else "ESTICADO/ENCURTADO"
    return row


def add_overlay(report, segment):
    """Anota um pedaço da animação que ficou, e o zoom que ele recebeu.

    Args:
        report (Report): Relatório que recebe erros e avisos.
        segment (Segment): Pedaço da animação.
    """
    window = rounded((segment.source[0], segment.source[0] + segment.duration))
    report.overlay_kept.append(window)
    if abs(segment.scale - 1) > MIN_ZOOM_CHANGE:
        report.overlay_zoom.append({"overlay": window, "scale": round(segment.scale, 2), "pos": rounded(segment.position, 3)})


def add_video(report, segment, clock, planned):
    """Classifica um pedaço de vídeo ou foto.

    Args:
        report (Report): Relatório que recebe erros e avisos.
        segment (Segment): Pedaço de vídeo ou foto.
        clock (NarrationClock): Conversor de tempos.
        planned (list): O que o plano previa.
    """
    if segment.track == "overlay" or "project.mov" in segment.file:
        add_overlay(report, segment)
        return
    if segment.track == "filler" or "background_fill" in segment.file:
        return
    original = clock.original(segment.start)
    if segment.is_photo:
        window = [original, clock.original(segment.end - 1e-3)] if original is not None else None
        report.logos_photos.append({"file": segment.file, "time_original": window, "duration": round(segment.duration, 2), "scale": round(segment.scale, 3), "pos": rounded(segment.position, 3)})
    elif segment.file.startswith("Minhas ") or "predefini" in segment.file or original is None:
        report.tracks_extras.append({"kind": "video", "name": segment.track or "(sem nome)", "file": segment.file, "in_user_time": rounded((segment.start, segment.end), 1), "scale": round(segment.scale, 2), "pos": rounded(segment.position)})
    elif segment.file not in planned:
        report.videos_new.append({"file": segment.file, "time_original": [original, round(original + segment.duration, 2)], "source": rounded(segment.source, 1), "speed": round(segment.speed, 2)})
    else:
        report.clips.append(compare_clip(segment, original, planned[segment.file]))


def removed_windows(kept, planned):
    """Trechos da animação que sumiram. Com `planned`, só conta o que existia no plano.

    Args:
        kept (list): Trechos que ficaram.
        planned (list): O que o plano previa.

    Returns:
        tuple: Trechos que sumiram, e os que existiam no plano.
    """
    removed, cursor = [], 0.0
    for start, end in kept:
        if start - cursor > MIN_REMOVAL:
            removed.append([round(cursor, 2), round(start, 2)])
        cursor = max(cursor, end)
    if not planned:
        return removed, None
    overlaps = [(max(start, first), min(end, last)) for start, end in removed for first, last in planned]
    return removed, [rounded(window) for window in overlaps if window[1] - window[0] > MIN_REMOVAL]


def compare(draft, spec):
    """Compara o rascunho com o spec. Devolve o relatório como dicionário.

    Args:
        draft (dict): JSON do rascunho.
        spec (dict): Receita da montagem.

    Returns:
        dict: O relatório.
    """
    tracks, planned = read_tracks(draft), {}
    clock = NarrationClock(tracks)
    for clip in spec.get("clips", []):
        planned.setdefault(os.path.basename(clip["file"]), []).append(clip)
    report = Comparison(insertions=clock.insertions())
    for name, kind, segments in tracks:
        if kind != "video":
            if name not in ("narration", "") or segments:
                report.tracks_extras.append({"kind": kind, "name": name, "segments": len(segments), "files": sorted({segment.file for segment in segments})[:4]})
            continue
        for segment in segments:
            add_video(report, segment, clock, planned)
    report.overlay_kept.sort()
    report.overlay_removed, in_plan = removed_windows(report.overlay_kept, spec.get("overlay_segments"))
    return {**vars(report), **({"overlay_removed_vs_plan": in_plan} if in_plan is not None else {})}


# ---------- relatório ----------
def section(title, lines):
    """Um bloco do relatório.

    Args:
        title (str): Título.
        lines (list): Linhas de texto.

    Returns:
        list: Linhas do bloco.
    """
    return ["", f"## {title}", "", *lines]


def describe_clip(clip):
    """Linha de um clipe alterado.

    Args:
        clip (dict): Clipe do plano.

    Returns:
        str: A linha.
    """
    plan = f" (plano {clip['planned']['t']} {clip['planned']['speed']}x)" if clip["planned"] else ""
    return f"- {clip['change']}: {clip['file'][:50]} {clip['time_original']} fonte {clip['source']} {clip['speed']}x{plan}"


def to_markdown(draft, spec, report):
    """Relatório para ler.

    Args:
        draft (dict): JSON do rascunho.
        spec (dict): Receita da montagem.
        report (dict): Resultado de compare.

    Returns:
        str: O texto.
    """
    windows = spec.get("windows") or {}
    length = f"- duração no CapCut: {draft['duration'] / MICROSECONDS:.1f}s"
    if windows:
        length += f" · narração planejada: {max(window[1] for window in windows.values()):.1f}s"
    removed = []
    for start, end in report.get("overlay_removed_vs_plan", report["overlay_removed"]):
        item = next((name for name, window in windows.items() if window[0] <= start < window[1]), "")
        removed.append(f"- {start}–{end}s ({end - start:.1f}s) {item}")
    lines = [f"# Edição do usuário — {draft.get('name')}", "", length]
    lines += [f"- INSERÇÃO do usuário em {row['in_user_time']} ({row['duration']}s; narração pulada {row['narration_skipped']}s) — todos os tempos abaixo já descontam isso" for row in report["insertions"]]
    lines += section("Overlay (animações) — CORTADO pelo usuário (tempo original)", removed)
    lines += section("Overlay AMPLIADO (zoom manual)", [f"- {row['overlay']} escala {row['scale']}× pos {row['pos']}" for row in report["overlay_zoom"]])
    lines += section("Logos/fotos que o usuário acrescentou na trilha de clipes", [f"- {row['file']} em {row['time_original']} ({row['duration']}s) escala {row['scale']} pos {row['pos']}" for row in report["logos_photos"]])
    lines += section("B-roll alterado", [describe_clip(clip) for clip in report["clips"] if clip["change"] != "equal"])
    lines += section("Vídeos novos (fora do plano)", [f"- {row['file']} em {row['time_original']} fonte {row['source']} {row['speed']}x" for row in report["videos_new"]])
    lines += section("Faixas/vinhetas extras do usuário", [f"- {row}" for row in report["tracks_extras"]])
    return "\n".join(lines)


def main(arguments=None):
    """Lê o rascunho, compara e mostra o relatório.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("draft", help="pasta do rascunho ou o draft_info.json")
    parser.add_argument("--spec", default="capcut_spec.json", help="spec que gerou o rascunho")
    parser.add_argument("--md", help="grava o relatório neste arquivo")
    parser.add_argument("--json", help="grava os dados neste arquivo")
    options = parser.parse_args(arguments)
    path, spec_path = Path(options.draft), Path(options.spec)
    draft = json.loads((path / "draft_info.json" if path.is_dir() else path).read_text(encoding="utf8"))
    spec = json.loads(spec_path.read_text(encoding="utf8")) if spec_path.exists() else {}
    report = compare(draft, spec)
    text = to_markdown(draft, spec, report)
    if options.md:
        Path(options.md).write_text(text, encoding="utf8")
    if options.json:
        Path(options.json).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf8")
    print(text)


if __name__ == "__main__":
    main()
