"""Palavras da transcrição e âncoras: como um ponto da fala vira um instante do vídeo."""

import json
import os
import re
import unicodedata
from pathlib import Path

# Transcrição do vídeo
TRANSCRIPTION = json.loads(Path(os.environ.get("TRANSCRIPTION", "transcription.json")).read_text(encoding="utf8"))
# Todas as palavras faladas, em ordem
WORDS = [word for segment in TRANSCRIPTION["segments"] for word in segment["words"]]
# Duração do áudio, em segundos
DURATION = TRANSCRIPTION["duration"]
# As imagens entram um pouco antes da palavra
LEAD = float(os.environ.get("LEAD", "0.15"))
# Distância máxima entre o instante aproximado de uma âncora e a palavra
MAX_DISTANCE = 6


def norm(text):
    """Minúsculas, sem acento, só letras e números: para comparar palavras.

    Args:
        text (str): Texto.

    Returns:
        str: O texto normalizado.
    """
    decomposed = unicodedata.normalize("NFD", text.lower())
    return re.sub(r"[^a-z0-9]", "", "".join(char for char in decomposed if unicodedata.category(char) != "Mn"))


def Anchor(approx, word, side="start"):
    """Instante da palavra mais próxima de `approx` segundos; `side="end"` usa o fim dela.

    Args:
        approx (float): Segundo aproximado.
        word (str): Palavra falada.
        side (str): start ou end.

    Returns:
        float: O instante.
    """
    prefix = norm(word)
    candidates = [item for item in WORDS if norm(item["word"]).startswith(prefix) and abs(item["start"] - approx) < MAX_DISTANCE]
    if not candidates:
        raise SystemExit(f"ancora nao encontrada: {approx} {word}")
    nearest = min(candidates, key=lambda item: abs(item["start"] - approx))
    return round(nearest[side] - (LEAD if side == "start" else 0), 2)


def Phrase(phrase):
    """Âncora por frase, que resiste a cortes no áudio: a primeira ocorrência depois da cena anterior.

    Args:
        phrase (str): Frase falada.

    Returns:
        dict: A âncora, resolvida na montagem.
    """
    return {"_phrase": phrase}


def resolve_phrase(phrase, after):
    """Instante da primeira ocorrência da frase depois de `after`.

    Args:
        phrase (str): Frase falada.
        after (float): Instante a partir do qual procurar.

    Returns:
        float: O instante.
    """
    prefixes = [norm(word) for word in phrase.split()]
    for index in range(len(WORDS) - len(prefixes) + 1):
        spoken = WORDS[index : index + len(prefixes)]
        if spoken[0]["start"] >= after + 0.05 and all(norm(word["word"]).startswith(prefix) for word, prefix in zip(spoken, prefixes)):
            return round(spoken[0]["start"] - LEAD, 2)
    raise SystemExit(f"frase nao encontrada apos {after:.1f}s: '{phrase}'")


def At(word, phrase, nth=1):
    """Âncora de peça sem tempo chutado: a `nth`-ésima ocorrência de `word` a partir do início de `phrase`.

    Args:
        word (str): Palavra falada.
        phrase (str): Frase falada.
        nth (int): Qual das ocorrências usar.

    Returns:
        tuple: Palavra e instante.
    """
    start, prefix = resolve_phrase(phrase, 0.0), norm(word)
    found = [item for item in WORDS if item["start"] + 0.05 >= start and norm(item["word"]).startswith(prefix)]
    if len(found) < nth:
        raise SystemExit(f"At: palavra '{word}' nao encontrada depois de '{phrase}'")
    return word, round(found[nth - 1]["start"], 2)


def resolve_at(at, after, until, where):
    """Instante de um `at` de peça: ("palavra", segundo aproximado), ou a próxima "palavra" falada entre `after` e `until`.

    Args:
        at (Union[str, tuple]): Palavra, ou (palavra, segundo aproximado).
        after (float): Instante a partir do qual procurar.
        until (float): Instante até o qual procurar.
        where (str): Lugar mencionado no aviso.

    Returns:
        float: O instante.
    """
    if isinstance(at, tuple):
        return Anchor(at[1], at[0])
    prefix = norm(at)
    for word in WORDS:
        if after + 0.05 <= word["start"] < until - 0.4 and norm(word["word"]).startswith(prefix):
            return round(word["start"] - LEAD, 2)
    raise SystemExit(f"{where}: palavra '{at}' nao achada entre {after:.1f} e {until:.1f}")


def spoken_text(start, end):
    """Texto falado no intervalo.

    Args:
        start (float): Início, em segundos.
        end (float): Fim, em segundos.

    Returns:
        str: O texto.
    """
    return " ".join(word["word"].strip() for word in WORDS if word["start"] >= start - 0.05 and word["end"] <= end + 0.3)


def clock(seconds):
    """Segundos → mm:ss.cc.

    Args:
        seconds (float): Tempo, em segundos.

    Returns:
        str: O tempo.
    """
    return f"{int(seconds // 60):02d}:{seconds % 60:05.2f}"
