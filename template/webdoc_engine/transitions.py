#!/usr/bin/env python3
"""Põe as transições no rascunho do CapCut, numa trilha só delas: apagou o pedaço, volta o corte seco.

O padrão é corte seco. Transição entra só onde a cena muda por um motivo:
    print        entrada de print de página (sozinha, sai do plano)
    item         próximo item de uma sequência, ou mudança de assunto
    bloco        começo de um bloco do vídeo
    comparacao   começo de uma comparação
    terminal     entrada de comando ou terminal
As quatro últimas são marcadas no blocks.py: TRANSITIONS=[('a_segundo','bloco'), ...]. Cada marca vai para a troca de cena mais perto.
Qual desenho cada situação usa, a duração, o máximo por vídeo e a distância mínima ficam no config.json (montagem.transicoes).

Cada transição é um .mp4 curto, desenhado com o quadro de antes e o de depois do corte, por cima de tudo menos o avatar.
Roda depois do postprocess_draft.py. Uso: transitions.py
"""

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import anchors
import blocks as config
import postprocess_draft
import project
import promo

# Situações, da mais importante para a menos: é a ordem de quem fica quando há transições demais
PRIORITY = ("bloco", "comparacao", "terminal", "item", "print")
# Distância máxima, em segundos, entre a marca e a troca de cena
SNAP = 2.0
# Distância mínima das pontas do vídeo, da propaganda e da vinheta, em segundos
CLEARANCE = 1.0
# Nome da trilha no CapCut e começo do nome dos arquivos
TRACK, FILE_PREFIX = "transicoes", "transicao_"
# Onde ficam os arquivos prontos, para refazer só o que mudou
CACHE_DIR = project.ANIMATION_DIR / "ov" / "transicoes"
# Trilhas que não entram no desenho: o avatar fica por cima, parado, e a transição não desenha a si mesma
LEFT_OUT = ("avatar", TRACK)


def scene_cuts(blocks):
    """Trocas de cena do plano.

    Args:
        blocks (list): Blocos do plano, em ordem.

    Returns:
        list: Instantes em que um bloco começa, ou em que o fundo volta a aparecer.
    """
    cuts = set()
    for before, block in zip([None, *blocks], blocks):
        cuts.add(block["s"])
        if before and block["s"] - before["e"] > 0.05:
            cuts.add(before["e"])
    return sorted(cuts)


def print_cuts(blocks):
    """Entradas de print de página. A mesma página em dois blocos seguidos não troca de cena.

    Args:
        blocks (list): Blocos do plano, em ordem.

    Returns:
        list: Os instantes.
    """
    return [block["s"] for before, block in zip([None, *blocks], blocks) if block["k"] == "P" and not (before and before["k"] == "P" and before.get("page") == block.get("page") and block["s"] - before["e"] < 0.05)]


def snap_marks(marks, times, cuts):
    """Leva cada marca do blocks.py para a troca de cena mais perto.

    Args:
        marks (list): Pares (âncora, situação).
        times (dict): Segundo de cada âncora.
        cuts (list): Trocas de cena.

    Returns:
        list: Pares (instante, situação).
    """
    placed, lost = [], []
    for anchor, use in marks:
        if use not in PRIORITY:
            raise project.ProjectError(f"TRANSITIONS: situação '{use}' não existe (há: {', '.join(PRIORITY)})")
        moment = anchors.parse_time(anchor, times)
        nearest = min(cuts, key=lambda cut: abs(cut - moment), default=None)
        if nearest is None or abs(nearest - moment) > SNAP:
            lost.append(f"{anchor} ({moment:.1f}s)")
            continue
        placed.append((nearest, use))
    if lost:
        raise project.ProjectError(f"TRANSITIONS: não há troca de cena perto de {', '.join(lost)}; acrescente a âncora em CUTS, ou tire a marca se a cena entra emendada em outra animação")
    return placed


def choose(candidates, most, distance):
    """Fica com as mais importantes, sem passar do máximo nem juntar duas.

    Args:
        candidates (list): Pares (instante, situação).
        most (int): Máximo de transições.
        distance (float): Distância mínima entre duas, em segundos.

    Returns:
        tuple: Escolhidas e deixadas de fora, em ordem de tempo.
    """
    chosen, left = {}, []
    for moment, use in sorted(candidates, key=lambda item: (PRIORITY.index(item[1]), item[0])):
        # A mesma troca marcada duas vezes: vale a situação mais importante
        if moment in chosen:
            continue
        if len(chosen) < most and all(abs(moment - other) >= distance for other in chosen):
            chosen[moment] = use
        else:
            left.append((moment, use))
    return sorted(chosen.items()), sorted(left)


def allowed(moment, end, cut):
    """True se há espaço para uma transição nesse instante.

    Args:
        moment (float): Instante no áudio original.
        end (float): Fim da parte animada (começo da vinheta).
        cut (PromoCut): Corte da propaganda.

    Returns:
        bool: True se há.
    """
    near_promo = cut.exists and cut.stop - CLEARANCE < moment < cut.resume + CLEARANCE
    return CLEARANCE < moment < end - CLEARANCE and not near_promo


def plan_transitions(plan, marks, times, cut, options):
    """Transições do vídeo.

    Args:
        plan (dict): Conteúdo do plan.json.
        marks (list): TRANSITIONS do blocks.py.
        times (dict): Segundo de cada âncora.
        cut (PromoCut): Corte da propaganda.
        options (dict): montagem.transicoes do config.json.

    Returns:
        tuple: Transições (dicionários com t, use, kind e duration, no tempo final) e as que ficaram de fora.
    """
    candidates = snap_marks(marks, times, scene_cuts(plan["blocks"])) + [(moment, "print") for moment in print_cuts(plan["blocks"])]
    candidates = [(moment, use) for moment, use in candidates if options[use]["tipo"] != "nenhuma" and allowed(moment, plan["end"], cut)]
    chosen, left = choose(candidates, options["maximo"], options["intervalo_minimo"])
    return [{"t": round(cut.to_final(moment), 3), "use": use, "kind": options[use]["tipo"], "duration": options[use]["duracao"]} for moment, use in chosen], left


def preview_module():
    """Desenhista de quadros do rascunho, que mora na skill.

    Returns:
        module: O módulo render_draft.
    """
    sys.path.insert(0, str(project.skill_root() / "scripts" / "preview"))
    import render_draft

    return render_draft


def frame_span(item, fps):
    """Quadros que a transição ocupa, com o corte no meio.

    Args:
        item (dict): A transição.
        fps (float): Quadros por segundo.

    Returns:
        tuple: Primeiro quadro e quantidade.
    """
    count = max(2, round(item["duration"] * fps))
    return round(item["t"] * fps) - count // 2, count


def render_all(items, draft_dir, colors):
    """Desenha as transições que ainda não estão prontas.

    Args:
        items (list): As transições.
        draft_dir (Path): Pasta do rascunho.
        colors (dict): Cores do config.json.

    Returns:
        list: Arquivo de cada uma, na mesma ordem.
    """
    render = preview_module()
    scenes = render.StillMaker(draft_dir, LEFT_OUT)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    script = (project.ANIMATION_DIR / "engine" / "transitions.js").read_bytes()
    files, pending = [], []
    for index, item in enumerate(items):
        first, count = frame_span(item, scenes.fps)
        # O quadro de antes e o de depois ficam parados durante a transição, e emendam nas duas pontas
        before, after = CACHE_DIR / f"{index:02d}_a.png", CACHE_DIR / f"{index:02d}_b.png"
        scenes.save(first - 1, before)
        scenes.save(first + count, after)
        digest = hashlib.sha1(script + json.dumps([item["kind"], count, colors]).encode() + before.read_bytes() + after.read_bytes()).hexdigest()[:10]
        output = CACHE_DIR / f"{FILE_PREFIX}{item['kind']}_{digest}.mp4"
        files.append(output)
        if not output.exists():
            pending.append({"kind": item["kind"], "frames": count, "before": str(before), "after": str(after), "output": str(output)})
    if pending:
        listing = CACHE_DIR / "lista.json"
        project.write_json(listing, {"fps": scenes.fps, "colors": colors, "items": pending})
        if subprocess.run(["node", "engine/rtrans.mjs", str(listing)], cwd=project.ANIMATION_DIR).returncode != 0:
            raise project.ProjectError("não deu para desenhar as transições")
    for path in CACHE_DIR.glob("*"):
        if path not in files:
            path.unlink()
    return files


def add_track(draft, items, files, fps):
    """Acrescenta a trilha de transições logo abaixo do avatar. Altera o rascunho.

    Args:
        draft (dict): JSON do rascunho.
        items (list): As transições.
        files (list): Arquivo de cada uma.
        fps (float): Quadros por segundo.
    """
    tracks, materials = draft["tracks"], draft["materials"]
    by_id = postprocess_draft.index_materials(materials)
    named = {track.get("name"): track for track in tracks}
    # Modelo a 1x e na tela toda: uma janela de animação ou, sem nenhuma, o fundo
    model = next(named[name]["segments"][0] for name in ("animacao", "prints", "filler") if named.get(name, {}).get("segments"))
    kind, base = by_id[model["material_id"]]
    # O fundo também mora em media/, então a pasta é a mesma
    folder = base["path"].rsplit("/", 1)[0]
    track = postprocess_draft.empty_track(TRACK)
    for item, file in zip(items, files):
        first, count = frame_span(item, fps)
        start, end = (round(frame * postprocess_draft.MICROSECONDS / fps) for frame in (first, first + count))
        material = {**base, "id": postprocess_draft.new_id(), "path": f"{folder}/{file.name}", "material_name": file.name, "duration": end - start, "width": 1920, "height": 1080}
        materials[kind].append(material)
        segment = postprocess_draft.clone_segment(model, material["id"], start, end - start, materials, by_id)
        segment.update(render_index=3, common_keyframes=[])
        segment["clip"] = {**segment["clip"], "scale": {"x": 1.0, "y": 1.0}}
        track["segments"].append(segment)
    position = next((index for index, other in enumerate(tracks) if other.get("name") == "avatar"), None)
    if position is None:
        position = max(index for index, other in enumerate(tracks) if other["type"] == "video") + 1
    else:
        # O avatar continua por cima da transição
        for segment in tracks[position]["segments"]:
            segment["render_index"] = 4
    tracks.insert(position, track)


def main():
    """Planeja, desenha e grava as transições no rascunho.

    Returns:
        int: Sempre 0; problema vira ProjectError.
    """
    preferences = project.channel_config()
    options = preferences["montagem"]["transicoes"]
    if not options["usar"]:
        print("transições: desligadas no config.json")
        return 0
    plan, cut = project.read_json(project.ANIMATION_DIR / "plan.json"), promo.project_cut()
    times, _ = anchors.resolve_times(anchors.load_anchors(), anchors.load_words())
    items, left = plan_transitions(plan, getattr(config, "TRANSITIONS", []), times, cut, options)
    for moment, use in left:
        print(f"  ficou em corte seco: {use} em {moment:.1f}s (perto demais de outra, ou passou do máximo)")
    if not items:
        print("transições: nenhuma")
        return 0
    draft_dir = project.capcut_drafts_dir() / project.load_config()["nome"]
    paths = postprocess_draft.draft_files(draft_dir)
    draft = project.read_json(paths[0])
    if any(track.get("name") == TRACK for track in draft["tracks"]):
        raise project.ProjectError("o rascunho já tem a trilha de transições: monte de novo")
    colors = preferences["visual"]["cores"]
    files = render_all(items, draft_dir, {"destaque": colors["destaque"], "grade": colors["grade"]})
    for file in files:
        shutil.copyfile(file, draft_dir / "media" / file.name)
    add_track(draft, items, files, draft.get("fps") or 30.0)
    for path in paths:
        path.write_text(json.dumps(draft, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    project.write_json(project.ANIMATION_DIR / "rascunho_original.json", draft)
    print("transições:", ", ".join(f"{item['kind']} em {int(item['t'] // 60)}:{item['t'] % 60:04.1f} ({item['use']})" for item in items))
    return 0


if __name__ == "__main__":
    project.run_cli(main)
