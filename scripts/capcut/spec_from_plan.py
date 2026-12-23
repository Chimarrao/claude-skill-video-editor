#!/usr/bin/env python3
"""Gera o spec do build_draft.py a partir do plano (plan.json e plan_data.py), da voz e da animação renderizada.

Uso, dentro de animacao/:
    python spec_from_plan.py --name "Título do vídeo" --voice ../pronto.wav --overlay output/project.mov
    python build_draft.py capcut_spec.json

A animação só entra nas janelas sem B-roll, então nada vaza sobre os clipes e cada janela é um bloco fácil de apagar.
ALTERNATIVES_BROLL.md diz, para cada animação, qual clipe esticar se ela for apagada.
"""

import argparse
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

# Script que gera os efeitos
SFX_SCRIPT = Path(__file__).resolve().parent.parent / "sfx" / "make_sfx_track.py"
# Trilha de efeitos do projeto
SFX_TRACK = Path("output/sfx_track.wav")
# Volume dos efeitos; 1 é o original
SFX_VOLUME = 0.5
# Pedaço de animação mais curto que isto, em segundos, só pisca na tela
MIN_OVERLAY_SEGMENT = 1.5
# Vão que conta como contínuo
TOLERANCE = 0.05
# Menor animação que vale uma alternativa em B-roll
MIN_ALTERNATIVE = 2.0
# Duração do menu com a cartela, em segundos
MENU_DURATION = 3.7
# Duração da vinheta final, em segundos
FINAL_DURATION = 6.9


def absolute(path):
    """Caminho completo, ou None.

    Args:
        path (Optional[str]): Caminho relativo.

    Returns:
        Optional[str]: Caminho completo, ou None.
    """
    return os.path.abspath(path) if path else None


def media_duration(path):
    """Duração do arquivo em segundos; 0 se não der para ler.

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        float: Segundos.
    """
    command = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]
    try:
        return float(subprocess.run(command, capture_output=True, text=True).stdout.strip())
    except ValueError:
        return 0.0


def clip_end(clip):
    """Fim do clipe na linha do tempo.

    Args:
        clip (dict): Clipe do plano.

    Returns:
        float: Segundos.
    """
    return clip["t_start"] + (clip["out"] - clip["in"]) / clip["speed"]


def clips_from(broll):
    """Clipes do BROLL do plan_data.py, em ordem de entrada.

    Args:
        broll (list): Lista BROLL do plan_data.py.

    Returns:
        list: Os clipes.
    """
    return [
        {"file": absolute(file), "in": clip_in, "out": clip_out, "speed": speed, "t_start": start, "item": item}
        for item, file, clip_in, clip_out, speed, start in sorted(broll, key=lambda clip: clip[5])
    ]


# ---------- janelas da animação ----------
def gaps_between(clips, duration):
    """Janelas sem clipe: [início, fim].

    Args:
        clips (list): Clipes do plano.
        duration (float): Duração, em segundos.

    Returns:
        list: As janelas.
    """
    gaps, cursor = [], 0.0
    for start, end in [*sorted((clip["t_start"], clip_end(clip)) for clip in clips), (duration, duration)]:
        if start - cursor > TOLERANCE:
            gaps.append([round(cursor, 3), round(start, 3)])
        cursor = max(cursor, end)
    return gaps


def merge(windows):
    """Junta janelas que se tocam.

    Args:
        windows (list): Janelas, como pares [início, fim].

    Returns:
        list: As janelas unidas.
    """
    merged = []
    for start, end in sorted(map(list, windows)):
        if merged and start <= merged[-1][1] + TOLERANCE:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def overlay_segments(clips, duration, light):
    """Janelas em que a animação aparece: fora dos clipes e nos rótulos leves. As curtas demais saem.

    Args:
        clips (list): Clipes do plano.
        duration (float): Duração, em segundos.
        light (list): Janelas dos rótulos leves.

    Returns:
        list: As janelas.
    """
    segments = gaps_between(clips, duration)
    if light:
        segments = merge(segments + light)
    dropped = [segment for segment in segments if segment[1] - segment[0] < MIN_OVERLAY_SEGMENT]
    if dropped:
        print(f"overlay: {len(dropped)} pedaço(s) < {MIN_OVERLAY_SEGMENT}s descartado(s) (piscar): " + ", ".join(f"{start:.1f}-{end:.1f}" for start, end in dropped))
    return [segment for segment in segments if segment not in dropped]


# ---------- alternativas ----------
def find_alternatives(clips, segments, windows, menu_duration):
    """Para cada animação de um item, até onde esticar o clipe anterior se ela for apagada.

    Args:
        clips (list): Clipes do plano.
        segments (list): Janelas da animação.
        windows (dict): Janela de cada cena.
        menu_duration (float): Duração da cartela de abertura do item, em segundos.

    Returns:
        list: As alternativas.
    """
    found = []
    for item, (start, end, kind) in sorted(windows.items(), key=lambda window: window[1][0]):
        for gap_start, gap_end in segments if kind == "item" else []:
            first, last = max(gap_start, start + menu_duration), min(gap_end, end)
            before = [clip for clip in clips if clip["item"] == item and clip_end(clip) <= first + TOLERANCE]
            if last - first < MIN_ALTERNATIVE or not before:
                continue
            clip = max(before, key=lambda clip: clip["t_start"])
            source_end = clip["out"] + (last - first) * clip["speed"]
            found.append({
                "item": item,
                "window": [round(first, 1), round(last, 1)],
                "extend": os.path.basename(clip["file"]),
                "src_from": clip["out"],
                "src_until": round(source_end, 1),
                "speed": clip["speed"],
                "fits": source_end <= media_duration(clip["file"]) + TOLERANCE,
            })
    return found


def write_alternatives(alternatives, path="ALTERNATIVES_BROLL.md"):
    """Tabela das alternativas.

    Args:
        alternatives (list): Resultado de find_alternatives.
        path (Path): Caminho do arquivo.
    """
    lines = [
        "# Se apagar a animação, estenda o B-roll (corte o overlay na janela e puxe a borda do clipe anterior)",
        "",
        "| item | janela (s) | estender clipe | fonte (s) | vel. | cabe no arquivo |",
        "|---|---|---|---|---|---|",
    ]
    for row in alternatives:
        fits = "sim" if row["fits"] else "NÃO (trocar fonte)"
        lines.append(f"| {row['item']} | {row['window'][0]}–{row['window'][1]} | {row['extend']} | {row['src_from']}→{row['src_until']} | {row['speed']}x | {fits} |")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf8")


# ---------- marca e efeitos ----------
def overlay_parts(files):
    """Partes da animação em sequência, para não precisar juntar arquivos de vários GB.

    Args:
        files (list): Arquivos.

    Returns:
        list: As partes, com início e duração.
    """
    parts, start = [], 0.0
    for file in files:
        duration = media_duration(file)
        parts.append({"file": absolute(file), "start": round(start, 4), "duration": round(duration, 4)})
        start += duration
    return parts


def brand_settings(plan, options):
    """Música, avatar e vinheta; a propaganda só entra com --with-promo e com o ponto dela no plano.

    Args:
        plan (dict): Conteúdo do plan.json.
        options (argparse.Namespace): Opções da linha de comando.

    Returns:
        dict: As opções da marca.
    """
    promo = plan.get("promo_t") if options.with_promo else None
    brand = {
        "promo_t": promo,
        "promo_resume": plan.get("promo_resume", promo) if promo is not None else None,
        "final_before_end": plan.get("final_before_end", FINAL_DURATION),
    }
    if promo is not None and options.custom_promo_video and options.custom_promo_audio:
        brand["custom_promo"] = {"video": absolute(options.custom_promo_video), "audio": absolute(options.custom_promo_audio)}
    return brand


def make_sfx():
    """Gera a trilha de efeitos, separada para o usuário ajustar o volume.

    Returns:
        dict: Arquivo e volume.
    """
    SFX_TRACK.parent.mkdir(exist_ok=True)
    subprocess.run([sys.executable, str(SFX_SCRIPT), "--out", str(SFX_TRACK)], check=True)
    return {"file": absolute(SFX_TRACK), "volume": SFX_VOLUME}


def build_spec(options, plan_data, plan):
    """Monta o spec completo. `plan` é None quando não há plan.json.

    Args:
        options (argparse.Namespace): Opções da linha de comando.
        plan_data (module): Módulo plan_data do projeto.
        plan (Optional[dict]): Conteúdo do plan.json; None se ele não existe.

    Returns:
        dict: A receita.
    """
    clips = clips_from(getattr(plan_data, "BROLL", []))
    spec = {"name": options.name, "voice": absolute(options.voice), "overlay": absolute(options.overlay), "cover_frame": absolute(options.cover), "clips": clips}
    if plan is not None:
        spec["windows"] = plan.get("windows")
        spec["menu_duration"] = plan.get("menu_duration", MENU_DURATION)
    details = plan or {}
    if details.get("overlay_light"):
        spec["overlay_light"] = details["overlay_light"]
    duration = details.get("duration") or max(map(clip_end, clips), default=0)
    spec["overlay_segments"] = overlay_segments(clips, duration, details.get("overlay_light") or [])
    spec["alternatives"] = find_alternatives(clips, spec["overlay_segments"], spec.get("windows") or {}, spec.get("menu_duration", MENU_DURATION))
    if options.overlay_parts:
        spec["overlay_parts"] = overlay_parts(options.overlay_parts)
    if options.filler:
        spec["filler"] = absolute(options.filler)
    if plan is not None and not options.no_branding:
        spec["brand"] = brand_settings(plan, options)
    if details.get("events") and not options.no_sfx:
        spec["sfx"] = make_sfx()
    # ampliação por fonte, para esconder bordas do clipe: {"trecho do nome": fator}
    spec["clip_zoom"] = getattr(plan_data, "CLIP_ZOOM", {})
    return spec


def parse_options(arguments):
    """Opções da linha de comando.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        argparse.Namespace: As opções.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", required=True, help="nome do projeto no CapCut")
    parser.add_argument("--voice", required=True, help="narração")
    parser.add_argument("--overlay", help="animação renderizada, com transparência")
    parser.add_argument("--overlay-parts", nargs="*", help="partes da animação, em ordem, no lugar de --overlay")
    parser.add_argument("--cover", help="quadro da capa")
    parser.add_argument("--filler", help="vídeo de fundo")
    parser.add_argument("--output", default="capcut_spec.json")
    parser.add_argument("--with-promo", action="store_true", help="liga a propaganda no meio do vídeo")
    parser.add_argument("--custom-promo-video", help="vídeo da propaganda própria, sem som")
    parser.add_argument("--custom-promo-audio", help="áudio da propaganda própria")
    parser.add_argument("--no-sfx", action="store_true", help="sem a trilha de efeitos")
    parser.add_argument("--no-branding", action="store_true", help="sem música, avatar, propaganda e vinheta")
    return parser.parse_args(arguments)


def main(arguments=None):
    """Lê o projeto da pasta atual e grava o spec.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    options = parse_options(arguments)
    sys.path.insert(0, os.getcwd())
    plan_file = Path("plan.json")
    plan = json.loads(plan_file.read_text(encoding="utf8")) if plan_file.exists() else None
    spec = build_spec(options, importlib.import_module("plan_data"), plan)
    if spec["alternatives"]:
        write_alternatives(spec["alternatives"])
    Path(options.output).write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf8")
    print(f"{len(spec['clips'])} clipes -> {options.output}")


if __name__ == "__main__":
    main()
