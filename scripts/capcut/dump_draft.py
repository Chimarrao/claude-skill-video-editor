#!/usr/bin/env python3
"""Lista as trilhas e os segmentos de um rascunho do CapCut. Somente leitura.

Uso: dump_draft.py <pasta do rascunho | arquivo .json> [--materials]
     --materials também mostra composições, volumes normalizados e áudios
"""

import json
import os
import sys
from pathlib import Path

# Tipos de material que um segmento pode usar
MATERIAL_KINDS = ("videos", "audios", "texts", "stickers", "drafts", "effects")
# Nomes que o CapCut já deu ao arquivo principal, do mais novo para o mais antigo
CONTENT_FILES = ("draft_content.json", "draft_info.json")


def content_file(path):
    """Arquivo principal do rascunho; aceita a pasta ou o próprio arquivo.

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        Path: O arquivo.
    """
    path = Path(path)
    if not path.is_dir():
        return path
    found = [path / name for name in CONTENT_FILES if (path / name).exists()]
    if not found:
        raise SystemExit(f"nenhum rascunho em {path}")
    return found[0]


def display_name(material):
    """Nome legível de um material.

    Args:
        material (dict): Material do rascunho.

    Returns:
        str: O nome.
    """
    file_name = os.path.basename((material.get("path") or "").replace("\\", "/"))
    return file_name or material.get("material_name") or material.get("name") or material.get("type") or "?"


def describe_segment(segment, materials):
    """Uma linha com tempo, origem, velocidade, volume, escala, posição e nome do material.

    Args:
        segment (dict): Segmento do rascunho.
        materials (dict): Tipo e material por identificador.

    Returns:
        str: A linha.
    """
    kind, material = materials.get(segment["material_id"], ("?", {}))
    target, source = segment["target_timerange"], segment.get("source_timerange") or {}
    geometry = segment.get("clip") or {}
    scale, position = geometry.get("scale") or {}, geometry.get("transform") or {}
    start, duration = target["start"] / 1e6, target["duration"] / 1e6
    return (
        f"  {start:8.2f}-{start + duration:8.2f} ({duration:6.2f}s) src {source.get('start', 0) / 1e6:7.2f}+{source.get('duration', 0) / 1e6:6.2f}"
        f" v={segment.get('speed')} vol={segment.get('volume')} esc=({scale.get('x')},{scale.get('y')}) pos=({position.get('x')},{position.get('y')})"
        f" [{kind}] {display_name(material)[:60]} {material.get('type', '')}"
    )


def draft_lines(draft):
    """Descrição do rascunho inteiro, linha a linha.

    Args:
        draft (dict): JSON do rascunho.

    Yields:
        str: A próxima linha.
    """
    materials = {item["id"]: (kind, item) for kind in MATERIAL_KINDS for item in draft["materials"].get(kind, [])}
    canvas = draft.get("canvas_config", {})
    yield f"{draft.get('name')} · {draft['duration'] / 1e6:.1f}s · canvas {canvas.get('width')}x{canvas.get('height')}"
    for index, track in enumerate(draft["tracks"]):
        yield f"\n=== trilha {index} {track['type']} name={track.get('name')!r} segs={len(track['segments'])}"
        yield from (describe_segment(segment, materials) for segment in track["segments"])


def material_lines(draft):
    """Composições, volumes normalizados e áudios.

    Args:
        draft (dict): JSON do rascunho.

    Yields:
        str: A próxima linha.
    """
    materials = draft["materials"]
    yield "\n--- composições ---"
    yield from (f"{item.get('id')} {item.get('name')} {item.get('duration', 0) / 1e6:.1f}" for item in materials.get("drafts", []))
    yield "--- volumes normalizados ---"
    yield from (f"{item['id'][:6]} {item.get('target_loudness')} {item.get('enable')}" for item in materials.get("loudnesses", [])[:12])
    yield "--- áudios ---"
    yield from (f"{item['id'][:8]} {item.get('name')} {item.get('type')} {item.get('duration', 0) / 1e6:.1f}" for item in materials.get("audios", []))


def main(arguments):
    """Imprime o rascunho pedido.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    options = {argument for argument in arguments if argument.startswith("--")}
    paths = [argument for argument in arguments if argument not in options]
    draft = json.loads(content_file(paths[0]).read_text(encoding="utf8"))
    print("\n".join(draft_lines(draft)))
    if options & {"--materials", "--materiais"}:
        print("\n".join(material_lines(draft)))


if __name__ == "__main__":
    main(sys.argv[1:])
