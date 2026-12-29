#!/usr/bin/env python3
"""Junta plano, janelas renderizadas, voz e efeitos em capcut_spec.json, a receita do rascunho.

É a última barreira antes do editor: não gera nada se algum gate reprovar.
"""

import blocks as config
import gate_broll_quality
import gate_burned_text
import project
import promo
import timeline

# Clipe mais curto que isso logo depois da propaganda é descartado (viraria um piscar)
MIN_CLIP_AFTER_PROMO = 2.0
# Idem para a sobra de clipe logo antes dela
MIN_CLIP_BEFORE_PROMO = 1.0


def spec_clips(plan_clips, cut, sources, durations):
    """Clipes de B-roll já ajustados ao corte. Devolve (clipes, erros).

    Args:
        plan_clips (list): Clipes do plano.
        cut (PromoCut): Corte da propaganda.
        sources (dict): Arquivo de cada fonte.
        durations (dict): Duração de cada arquivo, em segundos.

    Returns:
        tuple: Clipes e erros.
    """
    clips, errors = [], []
    for index, original in enumerate(plan_clips, start=1):
        for clip in timeline.cut_clip(original, cut):
            right_after = cut.exists and cut.resume - 1e-6 <= clip["t"] < cut.resume + 3
            right_before = cut.exists and abs(clip["t"] + clip["dur"] - cut.stop) < 1e-6
            if right_after and clip["dur"] < MIN_CLIP_AFTER_PROMO or right_before and clip["dur"] < MIN_CLIP_BEFORE_PROMO:
                continue
            # Trecho escolhido à mão pode encostar no fim da fonte
            margin = 0.05 if clip.get("fixo") else 0.5
            if clip["out"] > durations[clip["src"]] - margin:
                errors.append(f"clipe {index} passa do fim da fonte {clip['src']}")
            clips.append({"file": str(sources[clip["src"]]), "in": clip["in"], "out": clip["out"], "speed": clip["speed"], "t_start": clip["t"], "item": f"f{index:02d}"})
    return clips, errors


def overlay_parts(windows, cut, windows_dir):
    """Arquivos das janelas da animação com início e duração. Devolve (partes, erros).

    Args:
        windows (list): Janelas da animação.
        cut (PromoCut): Corte da propaganda.
        windows_dir (Path): Pasta dos vídeos das janelas.

    Returns:
        tuple: Partes e erros.
    """
    parts, errors = [], []
    for index, window in enumerate(windows):
        path = windows_dir / f"w{index:03d}.mov"
        if timeline.crosses_cut(window, cut):
            errors.append(f"a janela {index} ({window['s']}–{window['e']}s) atravessa o corte da propaganda")
        if not path.exists():
            errors.append(f"janela não renderizada: {path.name}")
        parts.append({"file": str(path), "start": window["s"], "duration": round(window["e"] - window["s"], 3)})
    return parts, errors


def empty_stretches(clips, parts, cut, end, longest):
    """Trechos da narração sem clipe nem janela: na tela ficaria só o fundo.

    Args:
        clips (list): Clipes da receita.
        parts (list): Partes do overlay.
        cut (PromoCut): Corte da propaganda.
        end (float): Fim da narração, em segundos.
        longest (float): Maior vão aceito: o plano deixa sem clipe só o que é curto demais para um.

    Returns:
        list: Erros, um por trecho.
    """
    covered = [(clip["t_start"], clip["t_start"] + (clip["out"] - clip["in"]) / clip["speed"]) for clip in clips]
    covered += [(part["start"], part["start"] + part["duration"]) for part in parts]
    if cut.exists:
        covered.append((cut.stop, cut.resume))
    errors, reached = [], 0.0
    for start, stop in sorted(covered) + [(end, end)]:
        if start - reached > longest:
            errors.append(f"só o fundo na tela de {reached:.1f}s a {start:.1f}s")
        reached = max(reached, stop)
    return errors


def build_spec(plan, cut, settings, clips, parts):
    """Monta o dicionário da receita.

    Args:
        plan (dict): Conteúdo do plan.json.
        cut (PromoCut): Corte da propaganda.
        settings (dict): Conteúdo do projeto.json.
        clips (list): Clipes do plano.
        parts (list): Partes do overlay.

    Returns:
        dict: A receita.
    """
    folder = project.ANIMATION_DIR
    brand = {**project.brand_options(), "final_before_end": project.ending_seconds()}
    if cut.exists:
        files = project.promo_files(settings["promo"])
        brand.update(promo_t=cut.stop, promo_resume=cut.resume, custom_promo={"video": str(files["video"]), "audio": str(files["audio"])})
    return {
        "name": settings["nome"],
        "voice": str(project.VIDEO_DIR / "pronto.wav"),
        "overlay": parts[0]["file"],
        "overlay_parts": parts,
        "filler": str(folder / f"fundo_preenchimento_{settings['slug']}.mp4"),
        "clips": clips,
        "sfx": {"file": str(folder / f"{settings['slug']}_sfx_trilha_separada.wav"), "volume": 0.5, "shifted": True},
        "brand": brand,
    }


def main():
    """Roda os gates e grava capcut_spec.json.

    Returns:
        int: Código de saída.
    """
    if gate_broll_quality.main() != 0:
        return 1
    problems = gate_burned_text.blocking_problems()
    cut = promo.project_cut()
    problems += promo.cut_problems(cut)
    if cut.exists and not project.has_brand_pack():
        problems.append("a propaganda precisa do pacote de marca (config.json, montagem.pacote_de_marca), e ele não existe")
    plan = project.read_json(project.ANIMATION_DIR / "plan.json")
    sources = {letter: project.find_source(video_id) for letter, video_id in config.SRC.items()}
    durations = {letter: project.media_duration(path) for letter, path in sources.items()}
    clips, clip_errors = spec_clips(plan["clips"], cut, sources, durations)
    parts, part_errors = overlay_parts(plan["windows"], cut, project.ANIMATION_DIR / "ov")
    problems += clip_errors + part_errors + empty_stretches(clips, parts, cut, plan["end"], config.MIN_F)
    if problems:
        print("!! RASCUNHO BLOQUEADO:")
        print("\n".join(f"   - {problem}" for problem in problems))
        return 1
    project.write_json(project.ANIMATION_DIR / "capcut_spec.json", build_spec(plan, cut, project.load_config(), clips, parts), indent=1)
    print(f"receita pronta: {len(clips)} clipes de B-roll, {len(parts)} janelas de animação")
    return 0


if __name__ == "__main__":
    project.run_cli(main)
