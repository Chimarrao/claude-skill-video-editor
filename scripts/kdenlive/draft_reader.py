"""Lê um rascunho do CapCut e devolve uma linha do tempo neutra, sem nada específico de editor.

Composições (a vinheta e a música do pacote de marca são rascunhos dentro do rascunho) são achatadas: cada peça de
dentro vira um clipe comum na trilha, no instante certo.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

# Marcador que o CapCut usa para a pasta do próprio rascunho
PLACEHOLDER = re.compile(r"##_draftpath_placeholder_[0-9A-F-]+_##")
# Microssegundos por segundo: unidade de tempo do CapCut
MICROSECONDS = 1_000_000


class DraftError(Exception):
    """Rascunho ausente ou com algo que não sabemos exportar."""


@dataclass
class Clip:
    """Um trecho de mídia na linha do tempo; tempos em microssegundos."""

    path: str  # arquivo de mídia
    start: int  # início na linha do tempo
    duration: int  # duração na linha do tempo
    source_start: int  # início dentro do arquivo
    speed: float = 1.0
    volume: float = 1.0
    scale: float = 1.0
    offset_x: float = 0.0  # deslocamento do centro, em meias larguras do quadro (convenção do CapCut)
    offset_y: float = 0.0  # idem na vertical, positivo para CIMA
    opacity: float = 1.0
    is_image: bool = False
    fade_in: int = 0
    fade_out: int = 0


@dataclass
class Track:
    """Trilha com nome, tipo (`video` ou `audio`) e clipes em ordem."""

    name: str
    kind: str
    clips: list = field(default_factory=list)


@dataclass
class Caption:
    """Uma legenda na tela."""

    text: str
    start: int
    duration: int


@dataclass
class Timeline:
    """Linha do tempo completa. As trilhas de vídeo vão da mais funda para a mais alta."""

    width: int
    height: int
    fps: float
    duration: int
    tracks: list
    captions: list
    caption_style: dict


def index_materials(draft):
    """Mapa id -> (tipo, material).

    Args:
        draft (dict): JSON do rascunho.

    Returns:
        dict: Tipo e material por identificador.
    """
    return {item["id"]: (kind, item) for kind, items in draft["materials"].items() if isinstance(items, list) for item in items if isinstance(item, dict) and "id" in item}


def resolve_path(path, draft_dir):
    """Troca o marcador do CapCut pela pasta real do rascunho.

    Args:
        path (Optional[str]): Caminho gravado no rascunho.
        draft_dir (Path): Pasta do rascunho.

    Returns:
        str: O caminho.
    """
    return PLACEHOLDER.sub(lambda _: str(draft_dir), path or "")


def segment_extras(segment, materials):
    """Materiais auxiliares do segmento, por tipo (velocidade, composição, fade...).

    Args:
        segment (dict): Segmento do rascunho.
        materials (dict): Tipo e material por identificador.

    Returns:
        dict: Material por tipo.
    """
    return {materials[reference][0]: materials[reference][1] for reference in segment.get("extra_material_refs", []) if reference in materials}


def segment_clip(segment, material, extras, draft_dir):
    """Converte um segmento simples num Clip.

    Args:
        segment (dict): Segmento do rascunho.
        material (dict): Material do rascunho.
        extras (dict): Materiais auxiliares, por tipo.
        draft_dir (Path): Pasta do rascunho.

    Returns:
        Clip: O clipe.
    """
    target = segment["target_timerange"]
    source = segment.get("source_timerange") or {"start": 0}
    geometry = segment.get("clip") or {}
    fade = extras.get("audio_fades", {})
    if abs(geometry.get("rotation", 0)) > 0.01:
        raise DraftError(f"rotação ainda não é exportada: {material.get('material_name') or material.get('path')}")
    return Clip(
        path=resolve_path(material.get("path"), draft_dir),
        start=target["start"],
        duration=target["duration"],
        source_start=source["start"],
        speed=segment.get("speed") or 1.0,
        volume=segment.get("volume", 1.0),
        scale=geometry.get("scale", {}).get("x", 1.0),
        offset_x=geometry.get("transform", {}).get("x", 0.0),
        offset_y=geometry.get("transform", {}).get("y", 0.0),
        opacity=geometry.get("alpha", 1.0),
        is_image=material.get("type") == "photo",
        fade_in=int(fade.get("fade_in_duration") or 0),
        fade_out=int(fade.get("fade_out_duration") or 0),
    )


def flatten_compound(segment, inner_draft, draft_dir):
    """Peças de uma composição, recortadas e deslocadas para a posição do segmento. Devolve uma lista de trilhas.

    Args:
        segment (dict): Segmento do rascunho.
        inner_draft (dict): Rascunho da composição.
        draft_dir (Path): Pasta do rascunho.

    Returns:
        list: Trilhas com as peças.
    """
    if (segment.get("speed") or 1.0) != 1.0:
        raise DraftError("composição com velocidade alterada ainda não é exportada")
    window_start = (segment.get("source_timerange") or {"start": 0})["start"]
    window_end = window_start + segment["target_timerange"]["duration"]
    shift = segment["target_timerange"]["start"] - window_start
    flattened = []
    for track in read_tracks(inner_draft, draft_dir):
        kept = []
        for clip in track.clips:
            start, end = max(clip.start, window_start), min(clip.start + clip.duration, window_end)
            if end <= start:
                continue
            clip.source_start += int((start - clip.start) * clip.speed)
            clip.start, clip.duration = start + shift, end - start
            # O volume da composição multiplica o de cada peça
            clip.volume *= segment.get("volume", 1.0)
            kept.append(clip)
        if kept:
            flattened.append(Track(track.name, track.kind, kept))
    return flattened


def read_tracks(draft, draft_dir):
    """Trilhas de vídeo e áudio de um rascunho, com as composições já achatadas.

    Args:
        draft (dict): JSON do rascunho.
        draft_dir (Path): Pasta do rascunho.

    Returns:
        list: As trilhas.
    """
    materials = index_materials(draft)
    tracks = []
    for raw in draft["tracks"]:
        if raw["type"] not in ("video", "audio"):
            continue
        name = raw.get("name") or raw["type"]
        main, extra_layers = Track(name, raw["type"]), {}
        for segment in raw["segments"]:
            _, material = materials[segment["material_id"]]
            extras = segment_extras(segment, materials)
            if "drafts" not in extras:
                main.clips.append(segment_clip(segment, material, extras, draft_dir))
                continue
            for level, inner in enumerate(flatten_compound(segment, extras["drafts"]["draft"], draft_dir)):
                # Cada camada da composição ocupa uma trilha própria, na mesma ordem de profundidade
                key = (inner.kind, level)
                extra_layers.setdefault(key, Track(f"{name} {level + 1}", inner.kind)).clips.extend(inner.clips)
        tracks += [track for track in (main, *extra_layers.values()) if track.clips]
    return tracks


def read_captions(draft):
    """Legendas nativas e o estilo da primeira delas (fonte, tamanho, altura na tela).

    Args:
        draft (dict): JSON do rascunho.

    Returns:
        tuple: Legendas e estilo.
    """
    materials = index_materials(draft)
    captions, style = [], {}
    for raw in draft["tracks"]:
        if raw["type"] != "text":
            continue
        for segment in raw["segments"]:
            _, material = materials[segment["material_id"]]
            text = json.loads(material["content"])["text"] if material.get("content", "").startswith("{") else material.get("content", "")
            span = segment["target_timerange"]
            captions.append(Caption(text.strip(), span["start"], span["duration"]))
            if not style:
                style = {
                    "size": float(material.get("font_size") or 7),
                    "color": material.get("text_color") or "#FFFFFF",
                    "offset_y": (segment.get("clip") or {}).get("transform", {}).get("y", -0.73),
                    "font_path": material.get("font_path") or "",
                    "outline": float(material.get("border_width") or 0),
                }
    return sorted(captions, key=lambda caption: caption.start), style


def read_draft(draft_dir):
    """Lê a pasta de um rascunho do CapCut e devolve a Timeline.

    Args:
        draft_dir (Path): Pasta do rascunho.

    Returns:
        Timeline: A linha do tempo.
    """
    draft_dir = Path(draft_dir)
    content = draft_dir / "draft_content.json"
    if not content.exists():
        raise DraftError(f"não é uma pasta de rascunho do CapCut: {draft_dir}")
    draft = json.loads(content.read_text(encoding="utf8"))
    canvas = draft["canvas_config"]
    captions, style = read_captions(draft)
    return Timeline(canvas["width"], canvas["height"], draft.get("fps") or 30.0, draft["duration"], read_tracks(draft, draft_dir), captions, style)


def missing_files(timeline):
    """Arquivos de mídia citados que não existem neste computador.

    Args:
        timeline (Timeline): Linha do tempo lida do rascunho.

    Returns:
        list: Os caminhos.
    """
    return sorted({clip.path for track in timeline.tracks for clip in track.clips if not Path(clip.path).exists()})
