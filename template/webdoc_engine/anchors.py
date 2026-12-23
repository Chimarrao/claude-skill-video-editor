"""Âncoras: nomes ligados a frases da narração, que dão o tempo de cada animação.

`anchors.txt` tem uma âncora por linha, `nome=frase exata`, NA ORDEM em que é falada (linhas com # são comentários).

Uso:
    anchors.py                      tempos reais, a partir da transcrição do áudio
    anchors.py "<narração>.txt"     sem áudio: confere se as frases existem, em ordem, e mostra a posição em %
"""

import re
import sys
import unicodedata
from pathlib import Path

import project

# Arquivo com as âncoras do vídeo
ANCHORS_FILE = project.ANIMATION_DIR / "anchors.txt"
# Transcrição com o tempo de cada palavra
TRANSCRIPTION_FILE = project.ANIMATION_DIR / "transcription.json"


def normalize(text):
    """Deixa só letras e números minúsculos, sem acento, para comparar palavras.

    Args:
        text (str): Texto.

    Returns:
        str: O texto normalizado.
    """
    decomposed = unicodedata.normalize("NFD", text.lower())
    without_accents = "".join(char for char in decomposed if unicodedata.category(char) != "Mn")
    return re.sub(r"[^a-z0-9]", "", without_accents)


def phrase_tokens(phrase):
    """Quebra a frase em palavras normalizadas, descartando as que viram vazio (ex.: um travessão).

    Args:
        phrase (str): Frase falada.

    Returns:
        list: As palavras.
    """
    return [token for token in (normalize(word) for word in phrase.split()) if token]


def find_phrase(tokens, phrase, start=0):
    """Posição da frase na lista de palavras normalizadas, a partir de `start`; None se não existir.

    Args:
        tokens (list): Palavras normalizadas da transcrição.
        phrase (str): Frase falada.
        start (int): Posição de partida.

    Returns:
        Optional[int]: A posição, ou None.
    """
    wanted = phrase_tokens(phrase)
    if not wanted:
        return None
    for position in range(start, len(tokens) - len(wanted) + 1):
        if tokens[position : position + len(wanted)] == wanted:
            return position
    return None


def load_anchors(path=ANCHORS_FILE):
    """Lê o arquivo de âncoras e devolve pares (nome, frase).

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        list: Os pares.
    """
    lines = Path(path).read_text(encoding="utf8").splitlines()
    return [tuple(line.split("=", 1)) for line in lines if line.strip() and not line.startswith("#")]


def load_words(path=TRANSCRIPTION_FILE):
    """Palavras da transcrição, em ordem, cada uma com texto (`w`), início (`s`) e fim (`e`).

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        list: As palavras.
    """
    transcription = project.read_json(path)
    if transcription is None:
        raise project.ProjectError("falta transcription.json (rode transcribe.py)")
    return [word for segment in transcription["segments"] for word in segment["words"]]


def locate(anchor_list, tokens):
    """Procura cada âncora depois da anterior. Devolve ({nome: posição}, [âncoras não achadas]).

    Args:
        anchor_list (list): Âncoras, como pares (nome, frase).
        tokens (list): Palavras normalizadas da transcrição.

    Returns:
        tuple: Posições e âncoras não achadas.
    """
    positions, missing = {}, []
    # A busca nunca volta: frase repetida casa com a ocorrência seguinte
    start, previous = 0, None
    for name, phrase in anchor_list:
        wanted = phrase_tokens(phrase)
        position = find_phrase(tokens, phrase, start + 1 if wanted == previous else start)
        if position is None:
            missing.append((name, phrase))
            continue
        positions[name] = start = position
        previous = wanted
    return positions, missing


def resolve_times(anchor_list, words):
    """Tempo de início de cada âncora. Devolve ({nome: segundos}, [não achadas]).

    Args:
        anchor_list (list): Âncoras, como pares (nome, frase).
        words (list): Palavras da transcrição, com texto e tempos.

    Returns:
        tuple: Tempos e âncoras não achadas.
    """
    positions, missing = locate(anchor_list, [normalize(word["w"]) for word in words])
    return {name: round(words[position]["s"], 2) for name, position in positions.items()}, missing


def parse_time(expression, times):
    """Converte `a_debian-.2`, `a_debian` ou um número em segundos.

    Args:
        expression (Union[str, float]): Âncora, âncora com ajuste, ou número.
        times (dict): Segundo de cada âncora.

    Returns:
        float: Segundos.
    """
    if isinstance(expression, (int, float)):
        return float(expression)
    match = re.fullmatch(r"(\w+?)([+-][\d.]+)?", expression)
    if not match or match.group(1) not in times:
        raise project.ProjectError(f"âncora desconhecida: {expression}")
    return times[match.group(1)] + float(match.group(2) or 0)


def main():
    """Mostra os tempos (com áudio) ou as posições (com o texto da narração).

    Returns:
        int: 1 se faltar alguma âncora.
    """
    anchor_list = load_anchors()
    if len(sys.argv) > 1:
        tokens = [normalize(word) for word in Path(sys.argv[1]).read_text(encoding="utf8").split()]
        positions, missing = locate(anchor_list, tokens)
        for name, position in positions.items():
            print(f"{name:14s} {100 * position / len(tokens):5.1f}%  {dict(anchor_list)[name]}")
    else:
        times, missing = resolve_times(anchor_list, load_words())
        for name, seconds in times.items():
            print(f"{name:14s} {int(seconds // 60)}:{seconds % 60:05.2f}")
    print("FALTAM OU ESTÃO FORA DE ORDEM:", missing or "nenhuma")
    return 1 if missing else 0


if __name__ == "__main__":
    project.run_cli(main)
