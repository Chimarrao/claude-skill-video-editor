#!/usr/bin/env python3
"""Mistura os efeitos sonoros do vídeo num .wav separado da voz, já deslocado pela propaganda.

Os eventos vêm de ev.json (gravado pela cena). Os efeitos da propaganda entram no ponto do corte.
"""

import subprocess

import project
import promo

# Volume de cada efeito (0 a 1); baixos de propósito, o usuário ajusta no editor
VOLUMES = {"whoosh": 0.20, "pop": 0.22, "tick": 0.15, "hit": 0.35}
# Volume de um efeito desconhecido
DEFAULT_VOLUME = 0.2
# Folga no fim da trilha, em segundos
TAIL_SECONDS = 7
# Pasta dos sons-base do projeto
SOUNDS_DIR = project.ANIMATION_DIR / "engine" / "assets" / "sfx"


def placed_events(events, cut):
    """Eventos (tempo final, som), sem os que caem no silêncio removido pelo corte.

    Args:
        events (list): Efeitos, como pares (segundo, som).
        cut (PromoCut): Corte da propaganda.

    Returns:
        list: Os efeitos.
    """
    return [(cut.to_final(time), sound) for time, sound in events if time <= cut.stop or time >= cut.resume]


def filter_graph(events, total, promo_start=None):
    """Monta o filtro do ffmpeg: atrasa cada som para o seu instante e soma tudo.

    `promo_start` é o instante do áudio de efeitos da propaganda, que é a última entrada (None = não há).

    Args:
        events (list): Efeitos, como pares (segundo, som).
        total (float): Duração do vídeo, em segundos.
        promo_start (Optional[float]): Início dos efeitos da propaganda.

    Returns:
        str: O filtro.
    """
    steps, labels = [], []
    layout = "aformat=sample_rates=48000:channel_layouts=stereo"
    for index, (time, sound) in enumerate(events):
        delay = int(time * 1000)
        steps.append(f"[{index}:a]{layout},volume={VOLUMES.get(sound, DEFAULT_VOLUME):.3f},adelay={delay}|{delay}[s{index}]")
        labels.append(f"[s{index}]")
    if promo_start is not None:
        delay = int(promo_start * 1000)
        steps.append(f"[{len(events)}:a]{layout},adelay={delay}|{delay}[promo]")
        labels.append("[promo]")
    steps.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=longest,apad,atrim=0:{total:.3f}[out]")
    return ";".join(steps)


def main():
    """Gera <slug>_sfx_trilha_separada.wav.

    Returns:
        int: 0.
    """
    config = project.load_config()
    cut = promo.project_cut()
    scene = project.read_json(project.ANIMATION_DIR / "ev.json")
    events = placed_events(scene["ev"], cut)
    if not events and not cut.exists:
        raise project.ProjectError("a cena não tem nenhum efeito sonoro (ev.json vazio)")
    total = scene["dur"] + cut.shift + TAIL_SECONDS
    inputs = [str(SOUNDS_DIR / f"{sound}.wav") for _, sound in events]
    if cut.exists:
        inputs.append(str(project.promo_files(config["promo"])["sfx"]))
    output = project.ANIMATION_DIR / f"{config['slug']}_sfx_trilha_separada.wav"
    command = ["ffmpeg", "-v", "error", "-y"]
    for path in inputs:
        command += ["-i", path]
    command += ["-filter_complex", filter_graph(events, total, cut.stop if cut.exists else None), "-map", "[out]", "-c:a", "pcm_s16le", str(output)]
    subprocess.run(command, check=True)
    print(f"efeitos sonoros: {len(events)} eventos, {total:.1f}s")
    return 0


if __name__ == "__main__":
    project.run_cli(main)
