#!/usr/bin/env python3
"""Gera a trilha de efeitos sonoros a partir dos eventos do plan.json: um .wav só, mudo entre os efeitos, para uma trilha separada.

Uso, em animacao/: make_sfx_track.py [--plan plan.json] [--out output/sfx_track.wav] [--gain 0.5]
Os sons-base ficam em assets/sfx/ (synth_sfx.sh gera de novo). Os volumes são baixos de propósito: o ajuste final é no CapCut.
"""

import argparse
import json
import subprocess
from pathlib import Path

# Pasta dos efeitos sonoros
SOUNDS = Path(__file__).resolve().parents[2] / "assets" / "sfx"
# Segundos mínimos entre dois sons iguais
MIN_INTERVAL = 0.12
# Ganho em que os volumes abaixo valem exatamente o que está escrito
REFERENCE_GAIN = 0.5


def sound_for(event):
    """(som, volume) de um evento do plano, pelo nome dele; None se não tem som.

    Args:
        event (str): Nome do evento.

    Returns:
        Optional[tuple]: Som e volume, ou None.
    """
    base, _, suffix = event.rpartition("-")
    if event == "end":
        return "hit", 0.35
    if suffix == "in":
        # Corte para B-roll é mais discreto que entrada de animação
        return "whoosh", 0.12 if base.startswith("b_") else 0.22
    if suffix == "out":
        return "whoosh", 0.06
    if suffix.startswith("i") and suffix[1:].isdigit():
        return "tick", 0.20
    if suffix.startswith(("g", "b")):
        return "pop", 0.16
    return None


def schedule(events):
    """Efeitos a tocar: (instante, som, volume, evento), sem repetir o mesmo som colado.

    Args:
        events (list): Eventos do plano, como pares (nome, segundo).

    Returns:
        list: Os efeitos.
    """
    scheduled, last_time = [], {}
    for event, time in events:
        choice = sound_for(event)
        if choice is None or time - last_time.get(choice[0], float("-inf")) < MIN_INTERVAL:
            continue
        last_time[choice[0]] = time
        scheduled.append((time, *choice, event))
    return scheduled


def mix_command(effects, duration, gain, output):
    """Comando do ffmpeg que mistura os efeitos sobre um silêncio com a duração do vídeo.

    Args:
        effects (list): Efeitos a tocar.
        duration (float): Duração, em segundos.
        gain (float): Volume geral.
        output (Path): Onde gravar.

    Returns:
        list: O comando.
    """
    command = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-t", f"{duration:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]
    steps, labels = [], ["[0:a]"]
    for index, (time, sound, volume, _) in enumerate(effects):
        command += ["-i", str(SOUNDS / f"{sound}.wav")]
        delay = int(time * 1000)
        level = volume * gain / REFERENCE_GAIN
        steps.append(f"[{index + 1}:a]aformat=sample_rates=44100:channel_layouts=stereo,adelay={delay}|{delay},volume={level:.3f}[s{index}]")
        labels.append(f"[s{index}]")
    steps.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=first,alimiter=limit=0.9[a]")
    return [*command, "-filter_complex", ";".join(steps), "-map", "[a]", str(output)]


def main(arguments=None):
    """Gera a trilha e, ao lado, a lista dos efeitos usados.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    parser = argparse.ArgumentParser(description="Trilha de efeitos sonoros")
    parser.add_argument("--plan", default="plan.json", type=Path)
    parser.add_argument("--out", default="output/sfx_track.wav", type=Path)
    parser.add_argument("--gain", type=float, default=REFERENCE_GAIN, help="ganho geral, de 0 a 1")
    options = parser.parse_args(arguments)
    plan = json.loads(options.plan.read_text(encoding="utf8"))
    effects = schedule(plan["events"])
    options.out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(mix_command(effects, plan["duration"] + 1, options.gain, options.out), check=True)
    listing = [{"t": round(time, 3), "sound": sound, "vol": volume, "event": event} for time, sound, volume, event in effects]
    options.out.with_name(f"{options.out.stem}_events.json").write_text(json.dumps(listing, indent=1), encoding="utf8")
    print(f"{len(effects)} efeitos -> {options.out} (trilha separada; ganho {options.gain})")


if __name__ == "__main__":
    main()
