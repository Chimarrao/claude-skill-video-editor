#!/usr/bin/env python3
"""Monta o plano do vídeo (plan.json) a partir da cena, das âncoras e do blocks.py.

1. escreve engine/data.js com os prints fixos e os tempos das âncoras;
2. abre a cena no Chrome para saber quando há animação (iv.json);
3. transforma os intervalos em blocos, preenche os vãos com B-roll e grava data.js + plan.json.
"""

import json
import subprocess

import anchors
import blocks as config
import gate_broll_quality
import page_camera
import project
import promo
import sync_images
import timeline
import transitions
from PIL import Image

# Pasta do motor HTML
ENGINE_DIR = project.ANIMATION_DIR / "engine"


def page_blocks(times):
    """Blocos dos prints com marca-texto e os dados de cada página. Devolve (blocos, {página: dados}).

    Args:
        times (dict): Segundo de cada âncora.

    Returns:
        tuple: Blocos e dados das páginas.
    """
    blocks, pages = [], {}
    for anchor, length, page, marks in config.PAGES:
        start = anchors.parse_time(anchor, times)
        mark_list = [{"i": index, "t": round(anchors.parse_time(moment, times), 2)} for index, moment in marks]
        pages[page] = project.read_json(project.ANIMATION_DIR / "pages" / f"{page}.json")
        rects = [rect for mark in mark_list for rect in pages[page]["marks"][mark["i"]]["rects"]]
        with Image.open(project.ANIMATION_DIR / "pages" / f"{page}.png") as image:
            view = page_camera.camera(image, rects)
        blocks.append({"k": "P", "s": round(start, 2), "e": round(start + length, 2), "page": page, "marks": mark_list, "cam": view})
    return blocks, pages


def write_scene_data(blocks, times, pages, end, duration):
    """Grava engine/data.js, de onde a cena lê tempos e blocos.

    Args:
        blocks (list): Blocos do vídeo, com tipo, início e fim.
        times (dict): Segundo de cada âncora.
        pages (dict): Dados de cada página mostrada.
        end (float): Fim, em segundos.
        duration (float): Duração, em segundos.
    """
    data = {"END": end, "DUR": round(duration, 2), "T": times, "BLK": blocks, "PAGES": pages, "MAXSHIFT": 6}
    (ENGINE_DIR / "data.js").write_text(f"window.D={json.dumps(data, ensure_ascii=False)};", encoding="utf8")


def scene_intervals():
    """Abre a cena no Chrome e devolve os intervalos de animação que ela registrou.

    Returns:
        list: Pares (início, fim).
    """
    subprocess.check_call(["node", "ivdump.mjs"], cwd=ENGINE_DIR)
    dump = project.read_json(project.ANIMATION_DIR / "iv.json")
    for message in dump["drop"]:
        print("  ", message)
    return [(start, stop) for start, stop, _ in dump["iv"]]


def footage_rules(times):
    """Converte o blocks.py nas regras usadas pela linha do tempo.

    Args:
        times (dict): Segundo de cada âncora.

    Returns:
        FootageRules: As regras.
    """
    hints = sorted(((anchors.parse_time(moment, times), letter, second, *speed) for moment, letter, second, *speed in config.HINTS), key=lambda hint: hint[0])
    stock_speed = project.channel_config()["broll"]["velocidade_de_banco"]
    return timeline.FootageRules(config.SRC, hints, config.SPEED, config.SPEED_PEOPLE, set(config.PEOPLE), config.ALT, config.FIXED, stock_speed)


def build_plan():
    """Calcula o plano completo e grava data.js e plan.json. Devolve o plano.

    Returns:
        dict: O plano.
    """
    sync_images.main()
    times, missing = anchors.resolve_times(anchors.load_anchors(), anchors.load_words())
    if missing:
        raise project.ProjectError(f"âncoras não encontradas na fala: {missing}")
    duration = project.media_duration(project.VIDEO_DIR / "pronto.wav")
    # Segundos finais reservados para a vinheta (o blocks.py pode trocar: 0 numa peça de propaganda)
    end = round(duration - getattr(config, "ENDING_SECONDS", project.ending_seconds()), 2)
    pages_blocks, pages = page_blocks(times)
    # Primeira passada: a cena precisa dos prints para desviar deles
    write_scene_data(pages_blocks, times, pages, end, duration)
    animation = timeline.animation_blocks(scene_intervals(), pages_blocks, end, config.MIN_F)
    cuts = [anchors.parse_time(cut, times) for cut in config.CUTS]
    gaps = timeline.split_gaps(timeline.gaps_between(animation, end), cuts, config.MIN_F)
    footage = timeline.footage_blocks(gaps, config.MIN_F, config.MAX_F)
    if any(block["k"] == "F" for block in footage) and not config.HINTS:
        raise project.ProjectError("há vãos para B-roll, mas HINTS está vazio no blocks.py")
    durations = {letter: project.media_duration(project.find_source(video_id)) for letter, video_id in config.SRC.items()}
    try:
        clips, warnings = timeline.allocate_clips(footage, footage_rules(times), timeline.FootageAllocator(durations, config.BAD))
    except timeline.NoFreeFootage as error:
        raise project.ProjectError(f"faltou B-roll: a fonte {error} e as reservas não têm trecho livre (baixe mais vídeos)") from error
    print("\n".join(warnings) or "B-roll: todas as dicas atendidas")
    # Blocos G são só fundo: não entram no plano
    all_blocks = sorted(animation + [block for block in footage if block["k"] == "F"], key=lambda block: block["s"])
    write_scene_data(all_blocks, times, pages, end, duration)
    plan = {"dur": round(duration, 2), "end": end, "blocks": all_blocks, "clips": clips, "windows": timeline.overlay_windows(all_blocks)}
    project.write_json(project.ANIMATION_DIR / "plan.json", plan, indent=1)
    return plan


def check_before_rendering(plan):
    """Confere o que só daria erro depois de horas de render: animação em cima do corte da propaganda e transição sem troca de cena.

    Args:
        plan (dict): O plano.

    Returns:
        list: Problemas; vazia se está tudo certo.
    """
    cut = promo.project_cut()
    problems = [f"animação de {window['s']} a {window['e']}s atravessa o corte da propaganda ({cut.stop} a {cut.resume}s): termine antes ou comece depois" for window in plan["windows"] if timeline.crosses_cut(window, cut)]
    times, _ = anchors.resolve_times(anchors.load_anchors(), anchors.load_words())
    try:
        transitions.snap_marks(getattr(config, "TRANSITIONS", []), times, transitions.scene_cuts(plan["blocks"]))
    except project.ProjectError as error:
        problems.append(str(error))
    return problems


def main():
    """Gera o plano, mostra o resumo e roda os gates imediatos.

    Returns:
        int: 1 se algum gate reprovar.
    """
    plan = build_plan()
    footage_seconds = sum(clip["dur"] for clip in plan["clips"])
    fast = sorted({clip["src"] for clip in plan["clips"] if clip["speed"] >= config.SPEED and not timeline.is_stock(config.SRC[clip["src"]])})
    print(f"a {config.SPEED:g}x: fontes {', '.join(fast) or 'nenhuma'}. Isso é para tela gravada e mão trabalhando; objeto parado, prateleira ou lugar sem gente pede 1.5 ou 1.2 no HINTS")
    animated = [block for block in plan["blocks"] if block["k"] == "A"]
    longest = sorted(((round(block["e"] - block["s"], 1), block["s"]) for block in animated), reverse=True)[:5]
    print(f"blocos de animação {len(animated)} · B-roll {len(plan['clips'])} clipes, {footage_seconds:.0f}s ({footage_seconds / plan['end']:.0%}) · janelas {len(plan['windows'])}")
    print("maiores blocos de animação (duração, início):", longest)
    collisions = timeline.overlaps(plan["blocks"])
    for footage, drawn in collisions:
        print("!! B-roll sobreposto à animação:", footage, drawn)
    problems = check_before_rendering(plan)
    for problem in problems:
        print("!!", problem)
    return 1 if collisions or problems or not gate_broll_quality.main() == 0 else 0


if __name__ == "__main__":
    project.run_cli(main)
