"""Arquivos que o plano grava no projeto: cenas, B-roll, menu, eventos, plan.json e PLAN.md."""

import json
import subprocess
from pathlib import Path

from planner.speech import DURATION, clock, spoken_text
from planner.state import MENU_DURATION, settings, state

# Pasta das cenas do projeto
SCENES = Path("src/scenes")
# Tempos dos eventos, lidos pelo motor de animação
EVENTS_FILE = SCENES / "scene1.meta"


def write_json(path, data, indent=1):
    """Grava em JSON, com os acentos legíveis.

    Args:
        path (Path): Caminho do arquivo.
        data (Any): Conteúdo a gravar.
        indent (Optional[int]): Recuo do JSON.
    """
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=indent), encoding="utf8")


def write_footage(clips):
    """Clipes do vídeo, e a prévia deles no editor (cópias pequenas em src/videos; o render final a ignora).

    Args:
        clips (list): Clipes do plano.
    """
    write_json(SCENES / "broll.json", clips)
    preview = [
        {"video": f"clip_{number:02d}", "t0": clip["t_start"], "dur": round(clip["t_end"] - clip["t_start"], 3), "speed": clip["speed"], "srcdur": round(clip["out"] - clip["in"], 3)}
        for number, clip in enumerate(clips, 1)
    ]
    write_json(SCENES / "preview.json", {"active": bool(settings.broll_preview and clips), "duration": DURATION, "clips": preview})


def write_menu():
    """Menu da lista: título, estilo e itens."""
    write_json(SCENES / "list.json", {"title": settings.menu_title, "style": settings.menu_style})
    details = [*settings.menu_details, *[""] * len(settings.menu)]
    write_json(SCENES / "menu.json", [{"label": name, "file": file if settings.menu_extensions else name, "color": color, "detail": detail} for (name, file, color), detail in zip(settings.menu, details)])


def write_scenes(scenes, events):
    """Cenas e eventos do motor de animação. A semente do projeto é preservada.

    Args:
        scenes (list): Cenas do plano.
        events (list): Eventos do plano, como pares (nome, segundo).
    """
    write_json(SCENES / "scenes.json", [{**scene, "light": False} for scene in scenes])
    # só tem efeito em vídeos com código na tela
    subprocess.run(["node", "scripts/tokenize.mjs"], check=False)
    try:
        seed = json.loads(EVENTS_FILE.read_text(encoding="utf8")).get("seed", 1)
    except (OSError, ValueError):
        seed = 1
    write_json(EVENTS_FILE, {"version": 0, "timeEvents": [{"name": name, "targetTime": moment} for name, moment in events], "seed": seed}, indent=2)


def write_plan(windows, events):
    """plan.json, lido pelos gates e pela montagem do CapCut.

    Args:
        windows (dict): Janela de cada cena.
        events (list): Eventos do plano, como pares (nome, segundo).
    """
    write_json("plan.json", {
        "duration": DURATION,
        "events": events,
        "windows": {scene_id: [round(window.start, 2), round(window.end, 2), window.kind] for scene_id, window in windows.items()},
        "life": state.life,
        "menu_duration": MENU_DURATION,
        "promo_t": state.promo[0],
        "promo_resume": state.promo[1],
        "final_before_end": settings.final_before_end,
        "overlay_light": state.overlay_light,
        "windows_video": state.pause_windows,
        "video_kind": settings.video_kind,
    })


def describe(scene):
    """O que aparece na cena, em uma linha.

    Args:
        scene (dict): Cena do plano.

    Returns:
        str: O texto.
    """
    kind = scene["kind"]
    if kind == "empty":
        return "(tela transparente)"
    if kind == "graph":
        return " + ".join(item["img"] for item in scene["items"] if item["img"])
    if kind == "impact":
        return " / ".join(scene["lines"])
    if kind == "shortlist":
        return f"lista curta ({len(scene['items'])}): " + " · ".join(item[1] for item in scene["items"])
    if kind == "broll":
        return "B-roll" + (f" · rótulo: {scene['label']}" if scene.get("label") else "")
    if kind == "timeline":
        return "linha do tempo"
    return f"{kind}: " + ", ".join(piece["kind"] for piece in scene["pieces"])


def write_markdown(scenes, starts, totals):
    """PLAN.md: a tabela das cenas com o trecho da fala, para revisar.

    Args:
        scenes (list): Cenas do plano.
        starts (dict): Entrada de cada cena, em segundos.
        totals (Totals): Totais do plano.
    """
    lines = [
        "# Plano de animações\n",
        f"Duração do áudio: {DURATION:.2f}s — cobertura {totals.coverage:.1f}% ({len(scenes)} blocos; vazio {totals.empty:.1f}s)\n",
        f"Imagens/grafos: {totals.images:.1f}s ({100 * totals.images / DURATION:.1f}%) · Texto de impacto: {totals.text:.1f}s ({totals.text_share:.1f}%)\n",
        "| # | id | tipo | início–fim | dur | trecho da fala | o que aparece |",
        "|---|---|---|---|---|---|---|",
    ]
    for number, (scene, start, end) in enumerate(zip(scenes, starts, [*starts[1:], DURATION]), 1):
        kind = "vazio" if scene["kind"] == "empty" else scene["kind"]
        lines.append(f"| {number} | `{scene['id']}` | {kind} | {clock(start)}–{clock(end)} | {end - start:.1f}s | {spoken_text(start, end)[:90]} | {describe(scene)} |")
    Path("PLAN.md").write_text("\n".join(lines) + "\n", encoding="utf8")
