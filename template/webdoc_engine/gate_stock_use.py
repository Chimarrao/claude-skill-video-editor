#!/usr/bin/env python3
"""Gate do uso de clipes prontos de banco (Shutterstock, Pixabay): repetição, clipes em sequência e clipe que não diz nada.

Regras do usuário (29/12/2026):
- o mesmo clipe não volta; só em vídeo de mais de 10 min, e só um do começo que reaparece no fim;
- dois seguidos é para caso pontual, três quase nunca: entre eles vai tela gravada, trecho de vídeo ou animação;
- (30/12/2026) clipe genérico não tapa buraco: cada um precisa de um motivo ligado à fala. Sem motivo, vai animação ou tela
  que mostre o que está sendo dito. O gate mostra a fala do trecho para ajudar a decidir.

Uso: gate_stock_use.py
Saída: 0 = ok · 1 = há problema. Escolha de propósito: STOCK_OK = {'a_ancora'} no blocks.py, com a âncora do clipe.
Motivo de cada clipe: STOCK_WHY = {'a_ancora': 'fala de cansaço, homem cansado'}.
"""

import anchors
import project
import timeline

# Duração, em segundos, a partir da qual um clipe do começo pode voltar no fim
LONG_VIDEO = 600
# O que conta como começo e como fim, em parte do vídeo
OPENING, CLOSING = 0.25, 0.8
# Vezes que um mesmo clipe pode aparecer, mesmo num vídeo longo
MAX_USES = 2
# Espaço entre dois clipes, em segundos, até o qual eles são seguidos
ADJACENT = 1.0
# Duplas seguidas aceitas por vídeo
MAX_PAIRS = 2
# Distância, em segundos, entre a âncora do STOCK_OK e o começo do clipe
ANCHOR_REACH = 1.0


def repeated(clips, end):
    """Clipes de banco que voltam sem poder.

    Args:
        clips (list): Clipes de banco do plano, em ordem.
        end (float): Fim da narração, em segundos.

    Returns:
        list: Pares (clipe, motivo).
    """
    problems, seen = [], {}
    for clip in clips:
        earlier = seen.setdefault(clip["src"], [])
        if earlier:
            allowed = end > LONG_VIDEO and len(earlier) < MAX_USES and earlier[-1] <= end * OPENING and clip["t"] >= end * CLOSING
            if not allowed:
                problems.append((clip, f"fonte {clip['src']} já apareceu em {earlier[-1]:.0f}s"))
        earlier.append(clip["t"])
    return problems


def in_sequence(clips):
    """Clipes de banco em sequência além do aceito.

    Args:
        clips (list): Clipes de banco do plano, em ordem.

    Returns:
        list: Pares (clipe, motivo).
    """
    runs = []
    for clip in clips:
        if runs and clip["t"] - (runs[-1][-1]["t"] + runs[-1][-1]["dur"]) <= ADJACENT:
            runs[-1].append(clip)
        else:
            runs.append([clip])
    problems = [(run[2], f"{len(run)} clipes de banco seguidos, desde {run[0]['t']:.0f}s") for run in runs if len(run) > 2]
    pairs = [run for run in runs if len(run) == 2]
    return problems + [(run[1], f"dupla de clipes de banco número {number} (máximo {MAX_PAIRS})") for number, run in enumerate(pairs, start=1) if number > MAX_PAIRS]


def spoken_text(words, clip):
    """O que é dito enquanto o clipe está na tela.

    Args:
        words (list): Palavras da transcrição.
        clip (dict): Clipe do plano.

    Returns:
        str: O texto.
    """
    return " ".join(word["w"].strip() for word in words if clip["t"] - 0.3 <= word["s"] < clip["t"] + clip["dur"])


def without_reason(clips, reasons, words):
    """Clipes de banco sem motivo escrito.

    Args:
        clips (list): Clipes de banco do plano, em ordem.
        reasons (list): Pares (instante, motivo).
        words (list): Palavras da transcrição.

    Returns:
        list: Pares (clipe, problema), com a fala do trecho.
    """
    explained = [moment for moment, reason in reasons if reason.strip()]
    return [(clip, f"sem motivo (STOCK_WHY). Mostrar a fala: «{spoken_text(words, clip)}»") for clip in clips if not any(abs(clip["t"] - moment) <= ANCHOR_REACH for moment in explained)]


def main():
    """Confere o plano.

    Returns:
        int: 1 se houver problema.
    """
    import blocks

    plan = project.read_json(project.ANIMATION_DIR / "plan.json")
    clips = [clip for clip in plan["clips"] if timeline.is_stock(blocks.SRC[clip["src"]])]
    words = anchors.load_words()
    times, _ = anchors.resolve_times(anchors.load_anchors(), words)
    accepted = [anchors.parse_time(anchor, times) for anchor in getattr(blocks, "STOCK_OK", ())]
    problems = [(clip, reason) for clip, reason in repeated(clips, plan["end"]) + in_sequence(clips) if not any(abs(clip["t"] - moment) <= ANCHOR_REACH for moment in accepted)]
    reasons = [(anchors.parse_time(anchor, times), reason) for anchor, reason in getattr(blocks, "STOCK_WHY", {}).items()]
    problems += without_reason(clips, reasons, words)
    for clip, reason in sorted(problems, key=lambda item: item[0]["t"]):
        print(f"  !! {clip['t']:.1f}s, fonte {clip['src']} ({blocks.SRC[clip['src']]}): {reason}")
    total, stock = sum(clip["dur"] for clip in plan["clips"]), sum(clip["dur"] for clip in clips)
    print(f"GATE CLIPE DE BANCO: {len(problems) or 'ok,'} {'problema(s),' if problems else ''} {stock / max(total, 1):.0%} do B-roll".replace("  ", " "))
    return 1 if problems else 0


if __name__ == "__main__":
    project.run_cli(main)
