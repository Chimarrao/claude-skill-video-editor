#!/usr/bin/env python3
"""Sugere trechos de um vídeo longo para virar Short.

Lê a narração do rascunho do CapCut (do jeito que o usuário deixou) e procura trechos que começam e terminam em frase completa,
cabem no tempo e se sustentam sozinhos. A nota só ordena: quem escolhe lê o texto.

Uso: suggest_shorts.py <rascunho> <transcription.json> [--min 20] [--max 58] [--count 8] [--json saida.json]
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent)]
from narration_clock import NarrationClock  # noqa: E402

# Duração de um Short, em segundos
MIN_SECONDS, MAX_SECONDS = 20, 58
# Pausa entre palavras que também encerra uma frase, em segundos
SENTENCE_PAUSE = 0.7
# Começo de frase que depende do que veio antes: sozinha, a pessoa não entende
DEPENDENT_START = re.compile(r"^(isso|isto|esse|essa|esses|essas|este|esta|ele|ela|eles|elas|lá|também|além|aliás|ou seja|por isso|nesse|nessa|dele|dela|já|e|mas|só que|porém|então|aí)\b", re.IGNORECASE)
# Palavras que puxam a curiosidade
HOOKS = re.compile(r"\b(nunca|ninguém|problema|segredo|pior|melhor|erro|verdade|mentira|grátis|de graça|acabou|morreu|proib\w+|perd\w+|cuidado|surpre\w+|primeir\w+|únic\w+|maior|bilh\w+|milh\w+)\b", re.IGNORECASE)
# Chamada para o próprio vídeo longo, que não faz sentido num Short
SELF_REFERENCE = re.compile(r"\b(neste vídeo|nesse vídeo|no próximo|daqui a pouco|como eu disse|vimos|deixa o like|se inscreve|inscreva|comenta|até o final|bora)\b", re.IGNORECASE)
# Parte de dois trechos que pode ser igual sem um repetir o outro
MAX_SHARED = 0.3


def sentences(words):
    """Junta as palavras em frases.

    Args:
        words (list): Palavras no tempo do vídeo.

    Returns:
        list: Dicionários com text, s e e.
    """
    found, current = [], []
    for index, word in enumerate(words):
        current.append(word)
        following = words[index + 1] if index + 1 < len(words) else None
        if following is None or re.search(r"[.?!…]$", word["w"].strip()) or following["s"] - word["e"] > SENTENCE_PAUSE:
            found.append({"text": " ".join(item["w"].strip() for item in current), "s": current[0]["s"], "e": current[-1]["e"]})
            current = []
    return found


def rate(group):
    """Nota de um trecho e os motivos.

    Args:
        group (list): Frases do trecho.

    Returns:
        tuple: Nota e motivos em texto.
    """
    first, text = group[0]["text"], " ".join(sentence["text"] for sentence in group)
    checks = [
        (3, "abre com pergunta", first.endswith("?")),
        (2, "abre com número", bool(re.search(r"\d", first))),
        (3, "abre com gancho", bool(HOOKS.search(first))),
        (1, "tem gancho no meio", bool(HOOKS.search(text[len(first):]))),
        (1, "primeira frase curta", len(first.split()) <= 12),
        (-4, "começo depende do que veio antes", bool(DEPENDENT_START.match(first))),
        (-3, "fala do próprio vídeo", bool(SELF_REFERENCE.search(text))),
        (1, "termina com frase fechada", bool(re.search(r"[.!]$", text))),
        (-1, "termina com pergunta no ar", text.endswith("?")),
    ]
    return sum(points for points, _, hit in checks if hit), [reason for _, reason, hit in checks if hit]


def candidates(words, clock, shortest=MIN_SECONDS, longest=MAX_SECONDS):
    """Todos os trechos possíveis, com nota.

    Args:
        words (list): Palavras no tempo do vídeo.
        clock (NarrationClock): Para saber onde está a propaganda.
        shortest (float): Duração mínima, em segundos.
        longest (float): Duração máxima.

    Returns:
        list: Dicionários com start, end, score, reasons e text.
    """
    lines, found = sentences(words), []
    for first in range(len(lines)):
        for last in range(first, len(lines)):
            start, end = lines[first]["s"], lines[last]["e"]
            if end - start > longest:
                break
            if end - start < shortest or clock.has_foreign_voice(start, end):
                continue
            group = lines[first : last + 1]
            score, reasons = rate(group)
            found.append({"start": round(start, 2), "end": round(end, 2), "score": score, "reasons": reasons, "text": " ".join(sentence["text"] for sentence in group)})
    return found


def best(found, count):
    """Os melhores, sem dois que mostrem quase a mesma coisa.

    Args:
        found (list): Trechos com nota.
        count (int): Quantidade.

    Returns:
        list: Os escolhidos, do melhor para o pior.
    """
    chosen = []
    # No empate, vale o que está mais perto de 40 segundos
    for item in sorted(found, key=lambda one: (-one["score"], abs(one["end"] - one["start"] - 40))):
        shared = (min(item["end"], other["end"]) - max(item["start"], other["start"]) for other in chosen)
        if all(length <= MAX_SHARED * (item["end"] - item["start"]) for length in shared):
            chosen.append(item)
        if len(chosen) == count:
            break
    return chosen


def main(arguments=None):
    """Mostra as sugestões.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        int: 1 se não há trecho possível.
    """
    parser = argparse.ArgumentParser(description="Trechos de um vídeo longo que podem virar Short")
    parser.add_argument("draft", type=Path)
    parser.add_argument("transcription", type=Path)
    parser.add_argument("--min", dest="shortest", type=float, default=MIN_SECONDS)
    parser.add_argument("--max", dest="longest", type=float, default=MAX_SECONDS)
    parser.add_argument("--count", type=int, default=8)
    parser.add_argument("--json", type=Path)
    options = parser.parse_args(arguments)
    clock = NarrationClock(json.loads((options.draft / "draft_info.json").read_text(encoding="utf8")))
    words = clock.words(json.loads(options.transcription.read_text(encoding="utf8")))
    chosen = best(candidates(words, clock, options.shortest, options.longest), options.count)
    if options.json:
        options.json.write_text(json.dumps(chosen, ensure_ascii=False, indent=1), encoding="utf8")
    for number, item in enumerate(chosen, start=1):
        print(f"{number}. {item['start']:.2f}s a {item['end']:.2f}s ({item['end'] - item['start']:.0f}s) · nota {item['score']} · {', '.join(item['reasons'])}\n   {item['text']}\n")
    if not chosen:
        print("nenhum trecho cabe no tempo pedido")
    return 0 if chosen else 1


if __name__ == "__main__":
    sys.exit(main())
